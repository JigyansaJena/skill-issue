#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    cin >> n;
    vector<long long> a(n);
    for (auto &x : a) cin >> x;
    long long total = 0;
    for (int i = 0; i < n - 1; i++) {
        total += a[i];
    }
    cout << total << "\n";
    return 0;
}
