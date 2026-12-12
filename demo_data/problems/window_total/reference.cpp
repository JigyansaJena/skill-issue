// Independent reference: different structure from the submission on purpose.
#include <cstdio>
int main() {
    int n;
    if (scanf("%d", &n) != 1) return 1;
    long long s = 0, v;
    while (n-- > 0 && scanf("%lld", &v) == 1) s += v;
    printf("%lld\n", s);
    return 0;
}
