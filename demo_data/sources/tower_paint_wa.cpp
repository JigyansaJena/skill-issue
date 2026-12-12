#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    cin >> n;
    vector<long long> h(n);
    for (auto &v : h) cin >> v;
    sort(h.begin(), h.end());
    long long coats = 0;
    for (int i = 0; i < n; i++) {
        coats += h[i] / 2;
    }
    cout << coats << "\n";
    return 0;
}
