#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <functional>
#include <iostream>
#include <set>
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

string octal_digits(long long v)
{
    if (v == 0)
        return "0";

    string s;
    while (v > 0)
    {
        s.push_back(char('0' + v % 8));
        v /= 8;
    }
    reverse(s.begin(), s.end());
    return s;
}

long long replace_digit(long long v, char from, char to)
{
    string s = to_string(v);
    for (char &c : s)
    {
        if (c == from)
            c = to;
    }
    return stoll(s);
}

using Button = function<long long(long long)>;

const vector<Button> buttons = {
    [](long long v) { return v == 0 ? 4LL : v * 10 + 4; },
    [](long long v) { return v * 9; },
    [](long long v) { return v == 0 ? 6LL : v * 10 + 6; },
    [](long long v) { return v / 2; },
    [](long long v) { return replace_digit(v, '1', '9'); },
    [](long long v) { return v * 7; },
    [](long long v) { return replace_digit(v, '0', '9'); },
    [](long long v) { return stoll(octal_digits(v)); },
    [](long long v) { return v < 10 ? 0LL : v / 10; },
};

void seqences(long long value, int left, set<long long> &seen)
{
    seen.insert(value);
    if (left == 0)
        return;

    for (const Button &press : buttons)
        seqences(press(value), left - 1, seen);
}

void infinite_sequences(long long value, set<long long> &seen)
{
    if (value>9999) 
        return;
    if (seen.count(value))
        return;
    seen.insert(value);
    
    for (const Button &press : buttons){

        infinite_sequences(press(value), seen);
    }
        
}

long long solve_part1(const vector<string> &lines)
{
    (void)lines;

    set<long long> seen;
    seqences(0, 3, seen);

    long long total = 0;
    for (long long v : seen)
        total += v;
    return total;
}

long long solve_part2(const vector<string> &lines)
{
    (void)lines;

    set<long long> seen;
    infinite_sequences(0,seen);

    long long total = 0;
    for (long long v : seen)
        total += v;
    return total;
    return 0;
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
