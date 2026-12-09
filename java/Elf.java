import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Elf Calculator solver v3 (Java port of solver2 with a much wider backward beam).
 *
 * java -cp java Elf <puzzles.csv> <out.csv> [width] [bpo] [pins...]
 */
public class Elf {
    static final int NREG = 48;
    static final int ATOM_E = Integer.getInteger("atomE", 0);
    static final int RESTARTS = Integer.getInteger("restarts", 1);
    static final double NOISE = Double.parseDouble(System.getProperty("noise", "0.5"));
    static final int EVICT = Integer.getInteger("evict", 0);
    static long[][] STATS = Boolean.getBoolean("stats") ? new long[65][2] : null;
    static final char[] OPCH = {'+', '-', '*', '/'};

    // ---------------------------------------------------------------- puzzle IO
    static final class Puzzle {
        String id; long[] start; long[] targets; long limit;
    }

    static List<String> splitCsv(String line) {
        List<String> out = new ArrayList<>();
        StringBuilder sb = new StringBuilder();
        boolean q = false;
        for (int i = 0; i < line.length(); i++) {
            char c = line.charAt(i);
            if (q) {
                if (c == '"') {
                    if (i + 1 < line.length() && line.charAt(i + 1) == '"') { sb.append('"'); i++; }
                    else q = false;
                } else sb.append(c);
            } else if (c == '"') q = true;
            else if (c == ',') { out.add(sb.toString()); sb.setLength(0); }
            else sb.append(c);
        }
        out.add(sb.toString());
        return out;
    }

    static long[] parseArr(String s) {
        s = s.trim();
        s = s.substring(1, s.length() - 1).trim();
        if (s.isEmpty()) return new long[0];
        String[] p = s.split(",");
        long[] r = new long[p.length];
        for (int i = 0; i < p.length; i++) r[i] = Long.parseLong(p[i].trim());
        return r;
    }

    static List<Puzzle> load(String path) throws IOException {
        List<String> lines = Files.readAllLines(Paths.get(path), StandardCharsets.UTF_8);
        List<String> head = splitCsv(lines.get(0));
        int iId = head.indexOf("id"), iS = head.indexOf("starting_values"), iT = head.indexOf("targets"), iL = head.indexOf("value_limit");
        List<Puzzle> ps = new ArrayList<>();
        for (int k = 1; k < lines.size(); k++) {
            if (lines.get(k).isBlank()) continue;
            List<String> f = splitCsv(lines.get(k));
            Puzzle p = new Puzzle();
            p.id = f.get(iId); p.start = parseArr(f.get(iS)); p.targets = parseArr(f.get(iT)); p.limit = Long.parseLong(f.get(iL).trim());
            ps.add(p);
        }
        return ps;
    }

    // ---------------------------------------------------------------- hash map long -> int
    static final class LongIntMap {
        long[] keys; int[] vals; int mask, size;
        LongIntMap(int cap) { int c = Integer.highestOneBit(Math.max(16, cap * 2 - 1)) << 1; keys = new long[c]; vals = new int[c]; mask = c - 1; }
        void clear() { Arrays.fill(keys, 0L); size = 0; }
        static int h(long k) { k ^= k >>> 33; k *= 0xff51afd7ed558ccdL; k ^= k >>> 33; return (int) k; }
        int get(long k) { int i = h(k) & mask; while (true) { long x = keys[i]; if (x == 0) return -1; if (x == k) return vals[i]; i = (i + 1) & mask; } }
        /** insert if absent; returns true if inserted */
        boolean putIfAbsent(long k, int v) {
            if (size * 2 >= keys.length) grow();
            int i = h(k) & mask;
            while (true) { long x = keys[i]; if (x == 0) { keys[i] = k; vals[i] = v; size++; return true; } if (x == k) return false; i = (i + 1) & mask; }
        }
        void grow() {
            long[] ok = keys; int[] ov = vals;
            keys = new long[ok.length * 2]; vals = new int[ok.length * 2]; mask = keys.length - 1; size = 0;
            for (int i = 0; i < ok.length; i++) if (ok[i] != 0) putIfAbsent(ok[i], ov[i]);
        }
    }

    // ---------------------------------------------------------------- forward table
    // entry kinds: 0 = register, 1 = reg op reg, 2 = (C1 entry) op reg / reg op (C1 entry)
    static final class Table {
        int n; long[] v = new long[1 << 18]; byte[] cost = new byte[1 << 18]; byte[] kind = new byte[1 << 18];
        byte[] op = new byte[1 << 18]; byte[] side = new byte[1 << 18]; int[] a = new int[1 << 18]; int[] b = new int[1 << 18];
        LongIntMap map = new LongIntMap(1 << 18);
        void reset() { n = 0; map.clear(); }
        int add(long val, int c, int k, int o, int s, int aa, int bb) {
            if (n == v.length) {
                int m = n * 2;
                v = Arrays.copyOf(v, m); cost = Arrays.copyOf(cost, m); kind = Arrays.copyOf(kind, m); op = Arrays.copyOf(op, m);
                side = Arrays.copyOf(side, m); a = Arrays.copyOf(a, m); b = Arrays.copyOf(b, m);
            }
            if (!map.putIfAbsent(val, n)) return -1;
            v[n] = val; cost[n] = (byte) c; kind[n] = (byte) k; op[n] = (byte) o; side[n] = (byte) s; a[n] = aa; b[n] = bb;
            return n++;
        }
    }

    /** x op y or 0 if illegal */
    static long apply(int op, long x, long y, long limit) {
        switch (op) {
            case 0: { long s = x + y; return (s > 0 && s <= limit) ? s : 0; }
            case 1: return x > y ? x - y : 0;
            case 2: { if (x > limit / y) return 0; long p = x * y; return p <= limit ? p : 0; }
            default: return (y > 1 && x % y == 0) ? x / y : 0;
        }
    }

    // ---------------------------------------------------------------- state & emission
    static final class State {
        long limit; long[] regs = new long[NREG]; long[] last = new long[NREG]; long clock;
        boolean[] pinned = new boolean[NREG];
        List<int[]> prog = new ArrayList<>();
        HashSet<Long> covered = new HashSet<>();

        int victim(boolean[] busy) {
            if (EVICT > 0) {
                int[] cnt = new int[70];
                for (int k = 0; k < NREG; k++) {
                    if (regs[k] == 0 && !busy[k] && !pinned[k]) return k;
                    if (regs[k] != 0) cnt[(64 - Long.numberOfLeadingZeros(regs[k])) / EVICT]++;
                }
                int bestB = -1, best = -1;
                for (int k = 0; k < NREG; k++) {
                    if (busy[k] || pinned[k] || regs[k] == 0) continue;
                    int b = (64 - Long.numberOfLeadingZeros(regs[k])) / EVICT;
                    if (best < 0 || cnt[b] > cnt[bestB] || (cnt[b] == cnt[bestB] && last[k] < last[best])) { best = k; bestB = b; }
                }
                return best;
            }
            int best = -1;
            for (int k = 0; k < NREG; k++) {
                if (busy[k] || pinned[k]) continue;
                if (regs[k] == 0) return k;
                if (best < 0 || last[k] < last[best]) best = k;
            }
            return best;
        }
        int emit(int op, int i, int j, boolean[] busy) {
            long v = apply(op, regs[i], regs[j], limit);
            if (v <= 0) throw new IllegalStateException("bad op " + op + " " + regs[i] + " " + regs[j]);
            int d = victim(busy);
            if (d < 0) throw new IllegalStateException("no free register");
            regs[d] = v; prog.add(new int[]{op, i, j, d});
            last[i] = ++clock; last[j] = ++clock; last[d] = ++clock;
            covered.add(v); busy[d] = true;
            return d;
        }
        int regOf(long v) {
            int best = -1;
            for (int k = 0; k < NREG; k++) if (regs[k] == v && (best < 0 || last[k] > last[best])) best = k;
            return best;
        }
    }

    // ---------------------------------------------------------------- solver
    final int width; final double bpo;
    final boolean useC3 = Boolean.parseBoolean(System.getProperty("c3", "false"));
    double noise = 0; Random rng = new Random(0);
    final int joinK = Integer.parseInt(System.getProperty("joinK", "16"));
    final Table F = new Table();
    long[] Rv = new long[NREG]; int[] Rreg = new int[NREG]; int nR;

    Elf(int width, double bpo) { this.width = width; this.bpo = bpo; }

    void buildTable(State st) {
        F.reset();
        nR = 0;
        HashSet<Long> seen = new HashSet<>();
        for (int k = 0; k < NREG; k++) {
            long x = st.regs[k];
            if (x != 0 && seen.add(x)) { Rv[nR] = x; Rreg[nR] = k; nR++; }
        }
        for (int i = 0; i < nR; i++) F.add(Rv[i], 0, 0, 0, 0, Rreg[i], 0);
        int c1s = F.n;
        for (int i = 0; i < nR; i++)
            for (int j = 0; j < nR; j++)
                for (int op = 0; op < 4; op++) {
                    if ((op == 0 || op == 2) && j < i) continue;
                    long v = apply(op, Rv[i], Rv[j], st.limit);
                    if (v > 0) F.add(v, 1, 1, op, 0, Rreg[i], Rreg[j]);
                }
        int c1e = F.n;
        for (int c = c1s; c < c1e; c++) {
            long x = F.v[c];
            for (int j = 0; j < nR; j++) {
                long y = Rv[j];
                for (int op = 0; op < 4; op++) {
                    long v = apply(op, x, y, st.limit);
                    if (v > 0) F.add(v, 2, 2, op, 0, c, Rreg[j]);
                    if (op == 1 || op == 3) {
                        v = apply(op, y, x, st.limit);
                        if (v > 0) F.add(v, 2, 2, op, 1, c, Rreg[j]);
                    }
                }
            }
        }
        c1Start = c1s; c1End = c1e; c2End = F.n;
        if (useC3) {
            for (int c = c1s; c < c1e; c++) {
                long x = F.v[c];
                for (int d = c; d < c1e; d++) {
                    long y = F.v[d];
                    for (int op = 0; op < 4; op++) {
                        long v = apply(op, x, y, st.limit);
                        if (v > 0) F.add(v, 3, 3, op, 0, c, d);
                        if (op == 1 || op == 3) {
                            v = apply(op, y, x, st.limit);
                            if (v > 0) F.add(v, 3, 3, op, 1, c, d);
                        }
                    }
                }
            }
        }
    }
    int c1Start, c1End, c2End;

    void collectLeaves(int e, boolean[] busy) {
        switch (F.kind[e]) {
            case 0: busy[F.a[e]] = true; break;
            case 1: busy[F.a[e]] = true; busy[F.b[e]] = true; break;
            case 2: collectLeaves(F.a[e], busy); busy[F.b[e]] = true; break;
            default: collectLeaves(F.a[e], busy); collectLeaves(F.b[e], busy);
        }
    }

    int emitEntry(State st, int e, boolean[] busy) {
        switch (F.kind[e]) {
            case 0: return F.a[e];
            case 1: return st.emit(F.op[e], F.a[e], F.b[e], busy);
            case 2: {
                int x = emitEntry(st, F.a[e], busy);
                int y = F.b[e];
                return F.side[e] == 0 ? st.emit(F.op[e], x, y, busy) : st.emit(F.op[e], y, x, busy);
            }
            default: {
                int x = emitEntry(st, F.a[e], busy);
                int y = emitEntry(st, F.b[e], busy);
                return F.side[e] == 0 ? st.emit(F.op[e], x, y, busy) : st.emit(F.op[e], y, x, busy);
            }
        }
    }

    // backward forms
    static final int B_ADD = 0, B_RSUB = 1, B_MUL = 2, B_MULADD = 3, B_MULSUB = 4;

    // beam node storage
    long[] nv; int[] ng, npar, nform, no, ne; int nn;
    void ensureNodes(int need) {
        if (nv == null || nv.length < need) {
            int m = Math.max(need, 1 << 16);
            nv = new long[m]; ng = new int[m]; npar = new int[m]; nform = new int[m]; no = new int[m]; ne = new int[m];
        }
    }

    // candidate buffers
    long[] cv; int[] cg, cpar, cform, co, ce; double[] cs; int cn;
    void addCand(long p, int g, int par, int form, int o, int e) {
        if (cn == cv.length) {
            int m = cn * 2;
            cv = Arrays.copyOf(cv, m); cg = Arrays.copyOf(cg, m); cpar = Arrays.copyOf(cpar, m); cform = Arrays.copyOf(cform, m);
            co = Arrays.copyOf(co, m); ce = Arrays.copyOf(ce, m); cs = Arrays.copyOf(cs, m);
        }
        cv[cn] = p; cg[cn] = g; cpar[cn] = par; cform[cn] = form; co[cn] = o; ce[cn] = e;
        cs[cn] = g + (63 - Long.numberOfLeadingZeros(p)) / bpo + (noise > 0 ? noise * rng.nextDouble() : 0);
        cn++;
    }

    /** Solve one target; emits its program. */
    void solveTarget(State st, long t) {
        buildTable(st);
        int direct = F.map.get(t);
        if (direct >= 0) {
            boolean[] busy = new boolean[NREG];
            collectLeaves(direct, busy);
            emitEntry(st, direct, busy);
            return;
        }
        // operand list: registers (cost 0) and C1 (cost 1)
        int nO = c1End;
        long limit = st.limit;
        if (cv == null) { int m = 1 << 20; cv = new long[m]; cg = new int[m]; cpar = new int[m]; cform = new int[m]; co = new int[m]; ce = new int[m]; cs = new double[m]; }
        ensureNodes(1 << 16);
        nn = 0;
        // root
        nv[0] = t; ng[0] = 0; npar[0] = -1; nn = 1;
        int[] layer = {0};
        int bestTot = Integer.MAX_VALUE, bestNode = -1, bestF = -1;
        long bestFormPack = 0;
        int bestPar = -1, bestForm = -1, bestO = -1, bestE = -1;
        LongIntMap seen = new LongIntMap(width * 4);
        for (int depth = 0; depth < 200 && layer.length > 0; depth++) {
            cn = 0;
            for (int li : layer) {
                long u = nv[li]; int g = ng[li];
                for (int o = 0; o < nO; o++) {
                    long ov = F.v[o]; int oc = F.cost[o];
                    int base = g + 1 + oc;
                    if (base >= bestTot) continue;
                    if (ov < u) cand(u - ov, base, li, B_ADD, o, -1);
                    else if (ov > u) cand(ov - u, base, li, B_RSUB, o, -1);
                    if (ov > 1) {
                        long q = u / ov, rem = u - q * ov;
                        if (rem == 0) { if (q > 0) cand(q, base, li, B_MUL, o, -1); }
                        else {
                            if (q > 0) {
                                int ei = F.map.get(rem);
                                if (ei >= 0 && base + 1 + F.cost[ei] < bestTot) cand(q, base + 1 + F.cost[ei], li, B_MULADD, o, ei);
                            }
                            long up = ov - rem;
                            if (u <= limit - up) {
                                int ei = F.map.get(up);
                                if (ei >= 0 && base + 1 + F.cost[ei] < bestTot) cand(q + 1, base + 1 + F.cost[ei], li, B_MULSUB, o, ei);
                            }
                        }
                    }
                }
            }
            // full join for the most promising nodes: u = f + p, u = f - p, u = p - f... with f anywhere in the table
            for (int k = 0; k < Math.min(joinK, layer.length); k++) {
                int li = layer[k];
                long u = nv[li]; int g = ng[li];
                if (g + 2 >= bestTot) continue;
                for (int f = 0; f < c2End; f++) {
                    long fv = F.v[f]; int fc = F.cost[f];
                    int base = g + 1 + fc;
                    if (base >= bestTot) continue;
                    long p; int form;
                    if (fv < u) { p = u - fv; form = B_ADD; } else if (fv > u) { p = fv - u; form = B_RSUB; } else continue;
                    int pi = F.map.get(p);
                    if (pi >= 0 && base + F.cost[pi] < bestTot) {
                        bestTot = base + F.cost[pi]; bestPar = li; bestForm = form; bestO = f; bestE = -1; bestF = pi;
                    }
                    if (fv > 1 && u % fv == 0) {
                        pi = F.map.get(u / fv);
                        if (pi >= 0 && base + F.cost[pi] < bestTot) {
                            bestTot = base + F.cost[pi]; bestPar = li; bestForm = B_MUL; bestO = f; bestE = -1; bestF = pi;
                        }
                    }
                }
            }
            // terminal check
            for (int c = 0; c < cn; c++) {
                int fi = F.map.get(cv[c]);
                if (fi >= 0) {
                    int tot = cg[c] + F.cost[fi];
                    if (tot < bestTot) { bestTot = tot; bestPar = cpar[c]; bestForm = cform[c]; bestO = co[c]; bestE = ce[c]; bestF = fi; }
                    cs[c] = Double.MAX_VALUE; // do not expand
                }
            }
            // prune: select top width by score among alive, dedupe by value
            Integer[] idx = selectTop(bestTot);
            seen.clear();
            int cnt = 0;
            int[] next = new int[Math.min(width, idx.length)];
            ensureNodes(nn + next.length + 1);
            for (Integer c : idx) {
                if (cnt >= width) break;
                if (!seen.putIfAbsent(cv[c], 1)) continue;
                nv[nn] = cv[c]; ng[nn] = cg[c]; npar[nn] = cpar[c]; nform[nn] = cform[c]; no[nn] = co[c]; ne[nn] = ce[c];
                next[cnt++] = nn++;
            }
            layer = Arrays.copyOf(next, cnt);
        }
        if (bestF < 0) throw new IllegalStateException("no plan for " + t);
        // reconstruct moves from terminal back to root: list in forward order
        List<int[]> moves = new ArrayList<>();
        moves.add(new int[]{bestForm, bestO, bestE});
        int p = bestPar;
        while (p > 0) { moves.add(new int[]{nform[p], no[p], ne[p]}); p = npar[p]; }
        boolean[] busy = new boolean[NREG];
        collectLeaves(bestF, busy);
        for (int[] m : moves) { collectLeaves(m[1], busy); if (m[2] >= 0) collectLeaves(m[2], busy); }
        int x = emitEntry(st, bestF, busy);
        for (int[] m : moves) {
            int o = emitEntry(st, m[1], busy);
            switch (m[0]) {
                case B_ADD: x = st.emit(0, x, o, busy); break;
                case B_RSUB: x = st.emit(1, o, x, busy); break;
                default: {
                    x = st.emit(2, x, o, busy);
                    if (m[0] != B_MUL) {
                        int e = emitEntry(st, m[2], busy);
                        x = st.emit(m[0] == B_MULADD ? 0 : 1, x, e, busy);
                    }
                }
            }
        }
    }

    void cand(long p, int g, int par, int form, int o, int e) { if (p > 0) addCand(p, g, par, form, o, e); }

    Integer[] selectTop(int bestTot) {
        // collect alive indices, partial sort by score
        int alive = 0;
        int[] ids = new int[cn];
        for (int c = 0; c < cn; c++) if (cs[c] < bestTot) ids[alive++] = c;
        if (alive == 0) return new Integer[0];
        int keep = Math.min(alive, width * 4);
        // nth-element via sorting a sample when large
        if (alive > keep) {
            double[] sc = new double[alive];
            for (int k = 0; k < alive; k++) sc[k] = cs[ids[k]];
            double thr = kth(sc, keep);
            int m = 0;
            int[] sel = new int[keep + 1024];
            for (int k = 0; k < alive && m < sel.length; k++) if (cs[ids[k]] <= thr) sel[m++] = ids[k];
            ids = Arrays.copyOf(sel, m); alive = m;
        }
        Integer[] out = new Integer[alive];
        for (int k = 0; k < alive; k++) out[k] = ids[k];
        Arrays.sort(out, (x, y) -> Double.compare(cs[x], cs[y]));
        return out;
    }

    static double kth(double[] a, int k) {
        // returns value of k-th smallest (1-based k) using quickselect
        int lo = 0, hi = a.length - 1, kk = k - 1;
        Random r = new Random(1);
        while (lo < hi) {
            double piv = a[lo + r.nextInt(hi - lo + 1)];
            int i = lo, j = hi;
            while (i <= j) {
                while (a[i] < piv) i++;
                while (a[j] > piv) j--;
                if (i <= j) { double t = a[i]; a[i] = a[j]; a[j] = t; i++; j--; }
            }
            if (kk <= j) hi = j; else if (kk >= i) lo = i; else break;
        }
        return a[kk];
    }

    static long gcd(long a, long b) { while (b != 0) { long t = a % b; a = b; b = t; } return a; }

    /** Values a >= minAtom such that >= 3 targets lie within +-E of a multiple of a. Greedy, disjoint target sets. */
    static long[] detectAtoms(long[] T, long limit, int E, long minAtom, int maxAtoms) {
        HashSet<Long> cand = new HashSet<>();
        for (int i = 0; i < T.length; i++) for (int j = 0; j < i; j++)
            for (int e1 = -E; e1 <= E; e1++) {
                long x = T[i] - e1; if (x <= 0) continue;
                for (int e2 = -E; e2 <= E; e2++) {
                    long y = T[j] - e2; if (y <= 0) continue;
                    long g = gcd(x, y);
                    if (g >= minAtom && g <= limit) cand.add(g);
                }
            }
        boolean[] used = new boolean[T.length];
        List<Long> atoms = new ArrayList<>();
        while (atoms.size() < maxAtoms) {
            long best = -1; int bestHits = 2; long bestErr = Long.MAX_VALUE;
            for (long g : cand) {
                int hits = 0; long err = 0;
                for (int k = 0; k < T.length; k++) {
                    if (used[k]) continue;
                    long r = T[k] % g, d = Math.min(r, g - r);
                    if (d <= E && T[k] >= g) { hits++; err += d; }
                }
                if (hits > bestHits || (hits == bestHits && hits > 2 && err < bestErr)) { best = g; bestHits = hits; bestErr = err; }
            }
            if (best < 0) break;
            atoms.add(best);
            for (int k = 0; k < T.length; k++) { long r = T[k] % best; if (Math.min(r, best - r) <= E && T[k] >= best) used[k] = true; }
        }
        return atoms.stream().mapToLong(Long::longValue).toArray();
    }

    List<int[]> solve(Puzzle pz, int pins, int order) { return solve(pz, pins, order, new long[0]); }

    List<int[]> solve(Puzzle pz, int pins, int order, long[] atoms) {
        State st = new State();
        st.limit = pz.limit;
        for (int k = 0; k < pz.start.length; k++) { st.regs[k] = pz.start[k]; st.covered.add(pz.start[k]); }
        boolean[] busy = new boolean[NREG];
        for (long d = 1; d <= Math.min(pins, pz.limit); d++) {
            int k = st.regOf(d);
            if (k < 0) {
                if (d == 1) { int s = 0; while (st.regs[s] == 0) s++; k = st.emit(3, s, s, busy); if (st.regs[k] != 1) throw new IllegalStateException(); }
                else k = st.emit(0, st.regOf(d - 1), st.regOf(1), busy);
            }
            st.pinned[k] = true;
        }
        for (long a : atoms) {
            if (!st.covered.contains(a)) solveTarget(st, a);
            int k = st.regOf(a);
            if (k >= 0) st.pinned[k] = true;
        }
        long[] ts = pz.targets.clone();
        if (order == 1) { for (int i = 0; i < ts.length / 2; i++) { long x = ts[i]; ts[i] = ts[ts.length - 1 - i]; ts[ts.length - 1 - i] = x; } }
        else if (order >= 2) { Random rnd = new Random(order); for (int i = ts.length - 1; i > 0; i--) { int j = rnd.nextInt(i + 1); long x = ts[i]; ts[i] = ts[j]; ts[j] = x; } }
        int pos = 0;
        if (STATS != null && Boolean.getBoolean("bypos")) synchronized (STATS) { STATS[64][0]++; STATS[64][1] += st.prog.size(); }
        for (long t : ts) {
            if (st.covered.contains(t)) continue;
            int before = st.prog.size();
            solveTarget(st, t);
            if (STATS != null) synchronized (STATS) { int b = Boolean.getBoolean("bypos") ? Math.min(pos, 64) : 64 - Long.numberOfLeadingZeros(t); STATS[b][0]++; STATS[b][1] += st.prog.size() - before; }
            pos++;
            if (!st.covered.contains(t)) throw new IllegalStateException("target not produced " + t);
        }
        return st.prog;
    }

    // ---------------------------------------------------------------- validation
    static String check(Puzzle p, List<int[]> prog) {
        long[] r = new long[NREG];
        for (int k = 0; k < p.start.length; k++) r[k] = p.start[k];
        HashSet<Long> rem = new HashSet<>();
        for (long t : p.targets) rem.add(t);
        for (long s : p.start) rem.remove(s);
        if (prog.size() > 4096) return "too long";
        for (int[] in : prog) {
            long a = r[in[1]], b = r[in[2]];
            if (a == 0 || b == 0) return "undefined";
            long v;
            switch (in[0]) {
                case 0: v = a + b; break;
                case 1: v = a > b ? a - b : -1; break;
                case 2: v = a > p.limit / b ? -1 : a * b; break;
                default: v = a % b == 0 ? a / b : -1;
            }
            if (v <= 0 || v > p.limit) return "illegal value";
            r[in[3]] = v; rem.remove(v);
        }
        return rem.isEmpty() ? null : "missing " + rem.size();
    }

    static String progJson(List<int[]> prog) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < prog.size(); i++) {
            int[] in = prog.get(i);
            if (i > 0) sb.append(',');
            sb.append("[\"\"").append(OPCH[in[0]]).append("\"\",").append(in[1]).append(',').append(in[2]).append(',').append(in[3]).append(']');
        }
        return sb.append(']').toString();
    }

    public static void main(String[] args) throws Exception {
        List<Puzzle> ps = load(args[0]);
        String out = args[1];
        int width = args.length > 2 ? Integer.parseInt(args[2]) : 400;
        double bpo = args.length > 3 ? Double.parseDouble(args[3]) : 6.0;
        int[] pins = args.length > 4 ? Arrays.stream(Arrays.copyOfRange(args, 4, args.length)).mapToInt(Integer::parseInt).toArray() : new int[]{6, 12};
        int lim = Integer.parseInt(System.getProperty("limit", "0"));
        if (lim > 0) ps = ps.subList(0, Math.min(lim, ps.size()));
        int step = Integer.parseInt(System.getProperty("step", "1"));
        if (step > 1) { List<Puzzle> s = new ArrayList<>(); for (int i = 0; i < ps.size(); i += step) s.add(ps.get(i)); ps = s; }
        final List<Puzzle> todo = ps;
        final int[] orders = Arrays.stream(System.getProperty("orders", "0").split(",")).mapToInt(Integer::parseInt).toArray();
        String[] res = new String[todo.size()];
        int[] lens = new int[todo.size()];
        AtomicInteger next = new AtomicInteger(), done = new AtomicInteger();
        int threads = Integer.parseInt(System.getProperty("threads", "" + Runtime.getRuntime().availableProcessors()));
        long t0 = System.currentTimeMillis();
        Thread[] th = new Thread[threads];
        for (int w = 0; w < threads; w++) {
            th[w] = new Thread(() -> {
                Elf solver = new Elf(width, bpo);
                int i;
                while ((i = next.getAndIncrement()) < todo.size()) {
                    Puzzle p = todo.get(i);
                    List<int[]> best = null;
                    long[] atoms = ATOM_E > 0 ? detectAtoms(p.targets, p.limit, ATOM_E, Long.getLong("atomMin", 1000), Integer.getInteger("atomMax", 3)) : new long[0];
                    for (int rs = 0; rs < RESTARTS; rs++)
                    for (int pin : pins) for (int order : orders) for (int seed = 0; seed < (atoms.length > 0 ? 2 : 1); seed++) {
                        solver.noise = rs == 0 ? 0 : NOISE; solver.rng = new Random(rs * 7919L + pin * 31 + seed);
                        try {
                            List<int[]> prog = solver.solve(p, pin, order, seed == 0 ? new long[0] : atoms);
                            String err = check(p, prog);
                            if (err == null && (best == null || prog.size() < best.size())) best = prog;
                            else if (err != null) System.err.println(p.id + " pin " + pin + ": " + err);
                        } catch (RuntimeException e) {
                            System.err.println(p.id + " pin " + pin + ": " + e);
                        }
                    }
                    res[i] = best == null ? null : progJson(best);
                    lens[i] = best == null ? -1 : best.size();
                    int d = done.incrementAndGet();
                    if (d % 50 == 0) System.err.printf("%d/%d  %.0fs%n", d, todo.size(), (System.currentTimeMillis() - t0) / 1000.0);
                }
            });
            th[w].start();
        }
        for (Thread x : th) x.join();
        long total = 0; int failed = 0;
        try (PrintWriter pw = new PrintWriter(new OutputStreamWriter(new FileOutputStream(out), StandardCharsets.UTF_8))) {
            pw.print("id,program\n");
            for (int i = 0; i < todo.size(); i++) {
                if (res[i] == null) { failed++; continue; }
                total += lens[i];
                pw.print(todo.get(i).id + ",\"" + res[i] + "\"\n");
            }
        }
        if (STATS != null) for (int b = 0; b < 65; b += 1) if (STATS[b][0] > 0) System.out.printf("bits %2d  n %5d  avg %.2f%n", b, STATS[b][0], STATS[b][1] / (double) STATS[b][0]);
        System.out.printf("puzzles %d failed %d total %d time %.0fs%n", todo.size(), failed, total, (System.currentTimeMillis() - t0) / 1000.0);
    }
}
