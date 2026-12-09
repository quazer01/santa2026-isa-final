import java.nio.file.*; import java.util.*;
/** For each puzzle: candidate atoms g = gcd(t_i - e1, t_j - e2) >= MIN; report atoms explaining >=3 targets within +-E. */
public class AtomProbe {
    static long gcd(long a, long b) { while (b != 0) { long t = a % b; a = b; b = t; } return a; }
    public static void main(String[] a) throws Exception {
        List<String> lines = Files.readAllLines(Paths.get(a[0]));
        Set<String> want = new HashSet<>(Arrays.asList(a[1].split(",")));
        int E = Integer.parseInt(a[2]); long MIN = Long.parseLong(a[3]);
        for (String line : lines.subList(1, lines.size())) {
            String id = line.substring(0, line.indexOf(','));
            if (!want.contains(id) && !a[1].equals("all")) continue;
            int s = line.indexOf("\"[", line.indexOf("\"[") + 2); // targets array
            String arr = line.substring(s + 2, line.indexOf("]", s));
            long[] T = Arrays.stream(arr.split(",")).map(String::trim).mapToLong(Long::parseLong).toArray();
            Map<Long, Integer> cand = new HashMap<>();
            for (int i = 0; i < T.length; i++) for (int j = 0; j < i; j++)
                for (int e1 = -E; e1 <= E; e1++) for (int e2 = -E; e2 <= E; e2++) {
                    long x = T[i] - e1, y = T[j] - e2; if (x <= 0 || y <= 0) continue;
                    long g = gcd(x, y); if (g >= MIN) cand.merge(g, 1, Integer::sum);
                }
            List<long[]> res = new ArrayList<>();
            for (long g : cand.keySet()) {
                int hits = 0;
                for (long t : T) { long r = t % g; if (r <= E || g - r <= E) hits++; }
                if (hits >= 3) res.add(new long[]{hits, g});
            }
            res.sort((p, q) -> Long.compare(q[0], p[0]));
            StringBuilder sb = new StringBuilder();
            for (int k = 0; k < Math.min(6, res.size()); k++) sb.append(" ").append(res.get(k)[1]).append("x").append(res.get(k)[0]);
            System.out.println(id + " n=" + T.length + " atoms:" + sb);
        }
    }
}
