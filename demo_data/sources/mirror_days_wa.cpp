#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    cin >> n;
    vector<long long> d(n);
    for (auto &v : d) cin >> v;
    long long best = 0;
    for (int i = 0; i < n - 1; i++) {
        best = max(best, d[i]);
    }
    cout << best << "\n";
    return 0;
}
