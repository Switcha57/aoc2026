#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <map>
#include <string>
#include <vector>

using namespace std;
const string WORLD = "roygbv";

vector<string> read_lines() {
    vector<string> lines;
    string line;
    while (getline(cin, line)) {
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }
        lines.push_back(move(line));
    }
    return lines;
}

long long solve_part1(const vector<string>& lines) {
    string s=  lines[0];
    long long ans = 0;
    map<char, int> mp;
    for (int i = 0; i < WORLD.size(); i++) {
        mp[WORLD[i]]=i;
    }
    char last = 'r';
    for (int i = 0; i < s.size(); i++) {
        ans += (mp[s[i]] - mp[last] + WORLD.size()) % WORLD.size(); 
        if (s[i] == last) {
            ans += WORLD.size();
        }
       // cout << " s[i]: " << s[i] << " last: " << last << " move: " << (mp[s[i]] - mp[last] + WORLD.size()) % WORLD.size() << endl;
        last = s[i];
    }
    return ans;
}

long long solve_part2(const vector<string>& lines) {
    string s=  lines[0];
    map<char, int> bucket;
    for (char c : s) {
        bucket[c]++;
    }
    map<char, int> mp;
    for (int i = 0; i < WORLD.size(); i++) {
        mp[WORLD[i]]=i;
    }
    vector<char> visit_order = {'r',  'v','b', 'g', 'y', 'o'};
    long long ans = 0;
    char last = 'r';
    for (int i = 0; i < visit_order.size(); i++) {
        char c = visit_order[i];
        if (bucket[c] == 0) {
            continue;
        }
        ans += (bucket[c] -1) * WORLD.size();
        ans += (mp[c] - mp[last] + WORLD.size()) % WORLD.size();
        if (c == last) {
            ans += WORLD.size();
        }
        //cout << " c: " << c << " last: " << last << " move: " << (mp[c] - mp[last] + WORLD.size()) % WORLD.size() << endl;
        last = c;
    }
    return ans;
}

int main(int argc, char* argv[]) {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    int part = 1;
    if (argc >= 2) {
        part = atoi(argv[1]);
    } else if (const char* env_part = getenv("AOC_PART")) {
        part = atoi(env_part);
    }

    auto lines = read_lines();
    if (part == 2) {
        cout << solve_part2(lines) << '\n';
    } else {
        cout << solve_part1(lines) << '\n';
    }
    return 0;
}
