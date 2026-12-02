#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>

using namespace std;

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
    (void)lines;
    return 0;
}

long long solve_part2(const vector<string>& lines) {
    (void)lines;
    return 0;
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
