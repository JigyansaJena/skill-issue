#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    cin >> n;
    vector<long long> c(n);
    for (auto &v : c) cin >> v;
    vector<long long> dp(n + 1, 0);
    for (int i = 2; i <= n; i++) {
        dp[i] = min(dp[i - 1] + c[i - 1], dp[i - 2] + c[i - 2]);
    }
    cout << dp[n] << "\n";
    return 0;
}
