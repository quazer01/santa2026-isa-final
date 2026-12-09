import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.regex.*;

/**
 * Set-of-values local search for Elf Calculator programs.
 *
 * A program is viewed as the set of values it computes (idea described in goodpjw2008's
 * "Deep Rebuild Annealing" notebook; this code is written from scratch). Moves:
 *   delete  : drop a non-target value if the rest is still generable from the starts;
 *   2 -> 1  : drop two values and add one new value u that repairs the set;
 *   1 -> 1  : plateau swap (random walk among equal-length sets).
 * Any candidate set is turned back into a program by a list scheduler with a
 * 48-register allocator; only programs that schedule are accepted.
 *
 * java -cp setopt SetOpt puzzles.csv submission.csv ids.txt seconds threads out.csv
 */
public class SetOpt {
    static final int NREG = 48;
    static final char[] OPS = {'+', '-', '*', '/'};

    static final class Puzzle { String id; long[] start; long[] targets; long limit; }

    // ------------------------------------------------------------------ IO
    static long[] parseLongs(String s) {
        s = s.replaceAll("[\\[\\]\" ]", "");
        if (s.isEmpty()) return new long[0];
        String[] p = s.split(",");
        long[] r = new long[p.length];
        for (int i = 0; i < p.length; i++) r[i] = Long.parseLong(p[i]);
        return r;
    }

    static List<String> splitCsv(String line) {
        List<String> out = new ArrayList<>();
        StringBuilder sb = new StringBuilder();
        boolean q = false;
        for (int i = 0; i < line.length(); i++) {
            char c = line.charAt(i);
            if (q) {
                if (c == '"') { if (i + 1 < line.length() && line.charAt(i + 1) == '"') { sb.append('"'); i++; } else q = false; }
                else sb.append(c);
            } else if (c == '"') q = true;
            else if (c == ',') { out.add(sb.toString()); sb.setLength(0); }
            else sb.append(c);
        }
        out.add(sb.toString());
        return out;
    }

    static final Pattern INS = Pattern.compile("\\[\"([-+*/])\",(\\d+),(\\d+),(\\d+)\\]");

    static int[][] parseProgram(String cell) {
        List<int[]> r = new ArrayList<>();
        Matcher m = INS.matcher(cell.replace("\"\"", "\"").replace(" ", ""));
        while (m.find()) r.add(new int[]{"+-*/".indexOf(m.group(1)), Integer.parseInt(m.group(2)), Integer.parseInt(m.group(3)), Integer.parseInt(m.group(4))});
        return r.toArray(new int[0][]);
    }

    static String programJson(int[][] prog) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < prog.length; i++) {
            if (i > 0) sb.append(',');
            sb.append("[\"").append(OPS[prog[i][0]]).append("\",").append(prog[i][1]).append(',').append(prog[i][2]).append(',').append(prog[i][3]).append(']');
        }
        return sb.append(']').toString();
    }

    static long apply(int op, long a, long b, long lim) {
        long v;
        switch (op) {
            case 0: v = a + b; break;
            case 1: v = a - b; break;
            case 2: if (b != 0 && a > lim / b) return -1; v = a * b; break;
            default: if (b == 0 || a % b != 0) return -1; v = a / b;
        }
        return (v >= 1 && v <= lim) ? v : -1;
    }

    /** Replay under the official rules; returns the sequence of computed values or null if invalid. */
    static long[] replay(Puzzle p, int[][] prog) {
        long[] reg = new long[NREG];
        Arrays.fill(reg, -1);
        for (int i = 0; i < p.start.length; i++) reg[i] = p.start[i];
        Set<Long> need = new HashSet<>();
        for (long t : p.targets) need.add(t);
        for (long s : p.start) need.remove(s);
        long[] vals = new long[prog.length];
        for (int k = 0; k < prog.length; k++) {
            int[] in = prog[k];
            if (reg[in[1]] < 0 || reg[in[2]] < 0) return null;
            long v = apply(in[0], reg[in[1]], reg[in[2]], p.limit);
            if (v < 0) return null;
            reg[in[3]] = v; vals[k] = v; need.remove(v);
        }
        return need.isEmpty() ? vals : null;
    }

    // ------------------------------------------------------------ set model
    final Puzzle P;
    final Set<Long> startSet = new HashSet<>(), targetSet = new HashSet<>();
    final Random rnd;

    SetOpt(Puzzle p, long seed) {
        P = p; rnd = new Random(seed);
        for (long s : p.start) startSet.add(s);
        for (long t : p.targets) if (!startSet.contains(t)) targetSet.add(t);
    }

    /** One way to make v from members of R: {op, a, b} encoded in a long[3] (op in [0]). */
    long[] derive(long v, Set<Long> R) {
        for (long a : R) {
            if (a < v && R.contains(v - a)) return new long[]{0, a, v - a};
            if (R.contains(v + a)) return new long[]{1, v + a, a};
            if (a > 1 && v % a == 0 && R.contains(v / a)) return new long[]{2, a, v / a};
            if (a <= P.limit / v && R.contains(v * a)) return new long[]{3, v * a, a};
        }
        return null;
    }

    boolean generable(long v, Set<Long> R) { return derive(v, R) != null; }

    /**
     * Closure: order the values of `vals` so each is derivable from starts + earlier ones.
     * `prio` orders the pending list (lower first). Returns the order, or the unreached remainder via `left`.
     */
    List<Long> closure(List<Long> vals, List<Long> left) {
        Set<Long> R = new HashSet<>(startSet);
        List<Long> order = new ArrayList<>(), pend = new ArrayList<>(vals);
        boolean prog = true;
        while (prog && !pend.isEmpty()) {
            prog = false;
            List<Long> rest = new ArrayList<>();
            for (long v : pend) {
                if (generable(v, R)) { R.add(v); order.add(v); prog = true; }
                else rest.add(v);
            }
            pend = rest;
        }
        if (left != null) { left.clear(); left.addAll(pend); }
        return pend.isEmpty() ? order : null;
    }

    /** Turn an ordered value list into a 48-register program, or null if registers overflow. */
    int[][] schedule(List<Long> order) {
        int n = order.size();
        Set<Long> R = new HashSet<>(startSet);
        long[][] der = new long[n][];
        for (int i = 0; i < n; i++) {
            long v = order.get(i);
            der[i] = deriveBest(v, R, order, i);
            if (der[i] == null) return null;
            R.add(v);
        }
        Map<Long, Integer> last = new HashMap<>();
        for (int i = 0; i < n; i++) { last.put(der[i][1], i); last.put(der[i][2], i); }
        int[] owner = new int[NREG];
        long[] content = new long[NREG];
        Map<Long, Integer> where = new HashMap<>();
        Deque<Integer> free = new ArrayDeque<>();
        for (int r = 0; r < NREG; r++) {
            if (r < P.start.length) { content[r] = P.start[r]; where.putIfAbsent(P.start[r], r); }
        }
        for (int r = NREG - 1; r >= 0; r--) {
            if (r >= P.start.length) free.push(r);
            else if (where.get(content[r]) != r || !last.containsKey(content[r])) free.push(r);
        }
        int[][] prog = new int[n][];
        for (int i = 0; i < n; i++) {
            long a = der[i][1], b = der[i][2];
            Integer ra = where.get(a), rb = where.get(b);
            if (ra == null || rb == null) return null;
            int op = (int) der[i][0];
            for (long x : new long[]{a, b}) {
                Integer rx = where.get(x);
                if (rx != null && last.get(x) == i) { where.remove(x); if (!free.contains(rx)) free.push(rx); }
            }
            if (free.isEmpty()) return null;
            int d = free.pop();
            long v = order.get(i);
            prog[i] = new int[]{op, ra, rb, d};
            if (last.containsKey(v) && last.get(v) > i) where.put(v, d);
            else free.push(d);
        }
        return prog;
    }

    /** Prefer operands whose last use is now (frees registers); otherwise any derivation. */
    long[] deriveBest(long v, Set<Long> R, List<Long> order, int i) {
        return derive(v, R);
    }

    // -------------------------------------------------------------- search
    int[][] best;
    List<Long> cur; // current value set, in a schedulable order

    long nTry, nClosureFail, nSchedFail, nOk, nPlateau, nNoCand;
    int[][] tryVals(List<Long> vals) {
        nTry++;
        List<Long> order = closure(vals, null);
        if (order == null) { nClosureFail++; return null; }
        int[][] pr = schedule(order);
        if (pr == null) {
            // second chance: shuffle ties by re-running closure on a lightly perturbed order
            List<Long> v2 = new ArrayList<>(order);
            for (int k = 0; k < 3 && pr == null; k++) {
                int i = rnd.nextInt(v2.size()), j = Math.min(v2.size() - 1, i + 1 + rnd.nextInt(4));
                Collections.swap(v2, i, j);
                List<Long> o2 = closure(v2, null);
                if (o2 != null) pr = schedule(o2);
            }
        }
        if (pr == null || replay(P, pr) == null) { nSchedFail++; return null; }
        nOk++;
        return pr;
    }

    static List<Long> valsOf(long[] seq, Set<Long> starts) {
        LinkedHashSet<Long> s = new LinkedHashSet<>();
        for (long v : seq) if (!starts.contains(v)) s.add(v);
        return new ArrayList<>(s);
    }

    /** Candidate repair values u for the first unreached value w, given reached set R. */
    List<Long> repairs(long w, Set<Long> R, Set<Long> W) {
        List<Long> c = new ArrayList<>();
        for (long a : R) {
            long[] us = {w - a, a - w, w + a, (a > 0 && w % a == 0) ? w / a : -1, (w > 0 && a % w == 0) ? a / w : -1, a <= P.limit / w ? w * a : -1};
            for (long u : us) if (u >= 1 && u <= P.limit && !W.contains(u) && !startSet.contains(u) && generable(u, R)) c.add(u);
        }
        return c;
    }

    Set<Long> reachedFrom(List<Long> vals, List<Long> left) {
        Set<Long> R = new HashSet<>(startSet);
        List<Long> pend = new ArrayList<>(vals);
        boolean prog = true;
        while (prog && !pend.isEmpty()) {
            prog = false;
            List<Long> rest = new ArrayList<>();
            for (long v : pend) { if (generable(v, R)) { R.add(v); prog = true; } else rest.add(v); }
            pend = rest;
        }
        left.clear(); left.addAll(pend);
        return R;
    }

    /** Remove `drop` from cur, then try to repair with one new value. Returns a program or null. */
    int[][] dropAndRepair(List<Integer> drop, boolean allowNoRepair, int maxCand) {
        List<Long> vals = new ArrayList<>();
        Set<Integer> ds = new HashSet<>(drop);
        for (int i = 0; i < cur.size(); i++) if (!ds.contains(i)) vals.add(cur.get(i));
        List<Long> left = new ArrayList<>();
        Set<Long> R = reachedFrom(vals, left);
        if (left.isEmpty()) return allowNoRepair ? tryVals(vals) : null;
        Set<Long> W = new HashSet<>(vals);
        for (int i : drop) W.add(cur.get(i));
        List<Long> cands = repairs(left.get(0), R, W);
        Collections.shuffle(cands, rnd);
        if (cands.isEmpty()) nNoCand++;
        int tried = 0;
        for (long u : cands) {
            if (tried >= maxCand) break;
            if (!repairsAll(u, R, left)) continue;
            tried++;
            // cheap pre-check: every unreached value must become reachable
            List<Long> v2 = new ArrayList<>(vals);
            int pos = Math.min(v2.size(), firstIndexOf(v2, left.get(0)));
            v2.add(pos, u);
            int[][] pr = tryVals(v2);
            if (pr != null) return pr;
        }
        return null;
    }

    /** Cheap filter: with u added, can every unreached value be re-derived (in some order)? */
    boolean repairsAll(long u, Set<Long> R, List<Long> left) {
        Set<Long> R2 = new HashSet<>(R);
        R2.add(u);
        List<Long> pend = new ArrayList<>(left);
        boolean prog = true;
        while (prog && !pend.isEmpty()) {
            prog = false;
            List<Long> rest = new ArrayList<>();
            for (long v : pend) { if (generable(v, R2)) { R2.add(v); prog = true; } else rest.add(v); }
            pend = rest;
        }
        return pend.isEmpty();
    }

    static int firstIndexOf(List<Long> l, long v) { int i = l.indexOf(v); return i < 0 ? l.size() : i; }

    void adopt(int[][] pr) {
        cur = valsOf(replay(P, pr), startSet);
        if (pr.length < best.length) best = pr;
    }

    int[][] run(int[][] start, long deadline) {
        best = start;
        cur = valsOf(replay(P, start), startSet);
        int[][] base = tryVals(cur);
        if (base == null) { System.out.println(P.id + " NOSCHED"); return start; }
        if (base.length < best.length) best = base;
        cur = valsOf(replay(P, base), startSet);
        while (System.currentTimeMillis() < deadline) {
            boolean improved = false;
            // single deletes
            List<Integer> idx = nonTargets();
            Collections.shuffle(idx, rnd);
            for (int i : idx) {
                if (System.currentTimeMillis() > deadline) break;
                int[][] pr = dropAndRepair(List.of(i), true, 0);
                if (pr != null && pr.length < cur.size()) { adopt(pr); improved = true; break; }
            }
            if (improved) continue;
            // 2 -> 1 on sampled pairs
            idx = nonTargets();
            int pairs = 0;
            outer:
            for (int s = 0; s < 500 && System.currentTimeMillis() < deadline; s++) {
                int i = idx.get(rnd.nextInt(idx.size())), j = idx.get(rnd.nextInt(idx.size()));
                if (i == j) continue;
                pairs++;
                int[][] pr = dropAndRepair(List.of(i, j), true, 40);
                if (pr != null && pr.length < cur.size()) { adopt(pr); improved = true; break outer; }
            }
            if (improved) continue;
            // plateau: 1 -> 1 swap
            for (int t = 0; t < 200 && System.currentTimeMillis() < deadline; t++) {
                int i = idx.get(rnd.nextInt(idx.size()));
                int[][] pr = dropAndRepair(List.of(i), false, 20);
                if (pr != null && pr.length <= cur.size()) { adopt(pr); nPlateau++; break; }
            }
        }
        return best;
    }

    List<Integer> nonTargets() {
        List<Integer> r = new ArrayList<>();
        for (int i = 0; i < cur.size(); i++) if (!targetSet.contains(cur.get(i))) r.add(i);
        return r;
    }

    // ---------------------------------------------------------------- main
    public static void main(String[] args) throws Exception {
        Map<String, Puzzle> puz = new HashMap<>();
        List<String> lines = Files.readAllLines(Paths.get(args[0]), StandardCharsets.UTF_8);
        for (String ln : lines.subList(1, lines.size())) {
            List<String> f = splitCsv(ln);
            Puzzle p = new Puzzle();
            p.id = f.get(0); p.start = parseLongs(f.get(1)); p.targets = parseLongs(f.get(2)); p.limit = Long.parseLong(f.get(3));
            puz.put(p.id, p);
        }
        Map<String, int[][]> sub = new HashMap<>();
        List<String> sl = Files.readAllLines(Paths.get(args[1]), StandardCharsets.UTF_8);
        for (String ln : sl.subList(1, sl.size())) {
            int c = ln.indexOf(',');
            sub.put(ln.substring(0, c), parseProgram(ln.substring(c + 1)));
        }
        List<String> ids = new ArrayList<>();
        for (String s : Files.readAllLines(Paths.get(args[2]))) if (!s.isBlank()) ids.add(s.trim());
        long secs = Long.parseLong(args[3]);
        int threads = Integer.parseInt(args[4]);
        long seedBase = args.length > 6 ? Long.parseLong(args[6]) : 1;
        ExecutorService ex = Executors.newFixedThreadPool(threads);
        Map<String, int[][]> out = new ConcurrentHashMap<>();
        List<Future<?>> fs = new ArrayList<>();
        for (String id : ids) {
            fs.add(ex.submit(() -> {
                Puzzle p = puz.get(id);
                int[][] st = sub.get(id);
                if (replay(p, st) == null) { System.out.println(id + " start program invalid/unparsed"); return null; }
                SetOpt o = new SetOpt(p, seedBase * 1000003L + id.hashCode());
                long t0 = System.currentTimeMillis();
                int[][] b = o.run(st, t0 + secs * 1000);
                boolean ok = replay(p, b) != null;
                System.out.printf("%s start %d best %d %s | try %d closureFail %d schedFail %d ok %d plateau %d noCand %d%n", id, st.length, b.length, ok ? "" : "INVALID", o.nTry, o.nClosureFail, o.nSchedFail, o.nOk, o.nPlateau, o.nNoCand);
                System.out.flush();
                if (ok && b.length < st.length) out.put(id, b);
                return null;
            }));
        }
        try { for (Future<?> f : fs) f.get(); } finally { ex.shutdownNow(); }
        try (PrintWriter w = new PrintWriter(Files.newBufferedWriter(Paths.get(args[5]), StandardCharsets.UTF_8))) {
            w.println("id,program");
            for (Map.Entry<String, int[][]> e : out.entrySet()) w.println(e.getKey() + ",\"" + programJson(e.getValue()).replace("\"", "\"\"") + "\"");
        }
        System.out.println("improved " + out.size());
    }
}
