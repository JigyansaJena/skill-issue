// Independent reference: linear count (the array is sorted, but we do not rely on it).
#include <cstdio>
int main() {
    int n; long long x;
    if (scanf("%d %lld", &n, &x) != 2) return 1;
    int c = 0; long long v;
    for (int i = 0; i < n && scanf("%lld", &v) == 1; ++i) if (v < x) ++c;
    printf("%d\n", c);
    return 0;
}
