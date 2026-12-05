#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>

using namespace std;

vector<string> read_lines()
{
    vector<string> lines;
    string line;
    while (getline(cin, line))
    {
        if (!line.empty() && line.back() == '\r')
        {
            line.pop_back();
        }
        lines.push_back(move(line));
    }
    return lines;
}

long long solve_part1(const vector<string> &lines)
{
    long long total = 0;
    for (const string &s : lines)
    {
        int n = s.size();
        for (int k = 1; k <= n; ++k)
        {
            bool ok = true;

            for (int i = 0; i < n && ok; ++i)
            {
                if (s[i] == '?')
                    continue;
                for (int j = i + k; j < n; j += k)
                {

                    if (s[j] != '?' && s[j] != s[i])
                    {
                        ok = false;
                        break;
                    }
                }
            }
            if (ok)
            {
                total += k;
                break;
            }
        }
    }
    return total;
}

long long solve_part2(const vector<string> &lines)
{

    long long total = 0;
    string s;
    for(auto line : lines)
    {
        s += line;
    }

    //printf("s: %s\n", s.c_str());
    int n = s.size();
    for (int k = 1; k <= n; ++k)
    {
        bool ok = true;
        for (int i = 0; i < n && ok; ++i)
        {
            if (s[i] == '?')
                continue;
            for (int j = i + k; j < n; j += k)
            {

                if (s[j] != '?' && s[j] != s[i])
                {
                    ok = false;
                    break;
                }
            }
        }
        if (ok)
        {
            total += k;
            return total;
        }
    }

    return total;
}

int main(int argc, char *argv[])
{
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    int part = 1;
    if (argc >= 2)
    {
        part = atoi(argv[1]);
    }
    else if (const char *env_part = getenv("AOC_PART"))
    {
        part = atoi(env_part);
    }

    auto lines = read_lines();
    if (part == 2)
    {
        cout << solve_part2(lines) << '\n';
    }
    else
    {
        cout << solve_part1(lines) << '\n';
    }
    return 0;
}
