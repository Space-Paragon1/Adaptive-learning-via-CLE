"""Reference solutions for every problem in the bank.

These are never sent to clients. They exist so the test suite can prove that
every problem is gradable: each reference solution must pass all of its
problem's test cases through the real grader (see tests/test_grader.py).
"""

REFERENCE_SOLUTIONS: dict[str, str] = {
    "sum_two": "function sum(a, b) { return a + b; }",
    "max_two": "function maxOfTwo(a, b) { return a > b ? a : b; }",
    "absolute_val": "function absolute(n) { return n < 0 ? -n : n; }",
    "is_even": "function isEven(n) { return n % 2 === 0; }",
    "reverse_string": "function reverseStr(s) { return s.split('').reverse().join(''); }",
    "is_palindrome": (
        "function isPalindrome(s) { const low = s.toLowerCase();"
        " return low === low.split('').reverse().join(''); }"
    ),
    "count_vowels": (
        "function countVowels(s) {"
        " return s.toLowerCase().split('').filter(c => 'aeiou'.includes(c)).length; }"
    ),
    "filter_evens": "function filterEvens(arr) { return arr.filter(n => n % 2 === 0); }",
    "array_sum": "function arraySum(arr) { return arr.reduce((s, n) => s + n, 0); }",
    "find_max": "function findMax(arr) { return Math.max(...arr); }",
    "unique_elements": "function unique(arr) { return [...new Set(arr)]; }",
    "factorial": "function factorial(n) { return n <= 1 ? 1 : n * factorial(n - 1); }",
    "fibonacci": (
        "function fib(n) { let a = 0, b = 1;"
        " for (let i = 0; i < n; i++) { [a, b] = [b, a + b]; } return a; }"
    ),
    "power": "function power(base, exp) { return exp === 0 ? 1 : base * power(base, exp - 1); }",
    "stack_impl": (
        "class Stack { constructor() { this.items = []; }"
        " push(val) { this.items.push(val); }"
        " pop() { return this.items.pop(); }"
        " peek() { return this.items[this.items.length - 1]; } }"
    ),
    "two_sum": (
        "function twoSum(nums, target) { const seen = new Map();"
        " for (let i = 0; i < nums.length; i++) {"
        " if (seen.has(target - nums[i])) return [seen.get(target - nums[i]), i];"
        " seen.set(nums[i], i); } }"
    ),
    "flatten_array": (
        "function flatten(arr) { return arr.reduce((acc, x) =>"
        " acc.concat(Array.isArray(x) ? flatten(x) : x), []); }"
    ),
    "celsius_to_fahrenheit": "function celsiusToFahrenheit(c) { return c * 9 / 5 + 32; }",
    "is_prime": (
        "function isPrime(n) { for (let i = 2; i * i <= n; i++) { if (n % i === 0) return false; }"
        " return n >= 2; }"
    ),
    "title_case": (
        "function titleCase(s) { return s.split(' ')"
        ".map(w => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase()).join(' '); }"
    ),
    "count_char": "function countChar(s, char) { return s.split(char).length - 1; }",
    "longest_word": (
        "function longestWord(sentence) { return sentence.split(' ')"
        ".reduce((a, b) => b.length > a.length ? b : a); }"
    ),
    "rotate_array": (
        "function rotateLeft(arr, k) { const n = arr.length ? k % arr.length : 0;"
        " return [...arr.slice(n), ...arr.slice(0, n)]; }"
    ),
    "chunk_array": (
        "function chunkArray(arr, size) { const res = [];"
        " for (let i = 0; i < arr.length; i += size) res.push(arr.slice(i, i + size)); return res; }"
    ),
    "array_intersection": (
        "function intersection(a, b) { const sb = new Set(b);"
        " return [...new Set(a.filter(x => sb.has(x)))].sort((x, y) => x - y); }"
    ),
    "second_largest": (
        "function secondLargest(arr) { const s = [...new Set(arr)].sort((a, b) => b - a);"
        " return s.length > 1 ? s[1] : null; }"
    ),
    "bubble_sort": (
        "function bubbleSort(arr) { const a = [...arr];"
        " for (let i = 0; i < a.length; i++) for (let j = 0; j < a.length - i - 1; j++)"
        " if (a[j] > a[j + 1]) [a[j], a[j + 1]] = [a[j + 1], a[j]]; return a; }"
    ),
    "merge_sorted": (
        "function mergeSorted(a, b) { const out = []; let i = 0, j = 0;"
        " while (i < a.length && j < b.length) out.push(a[i] <= b[j] ? a[i++] : b[j++]);"
        " return out.concat(a.slice(i), b.slice(j)); }"
    ),
    "sum_digits": "function sumDigits(n) { return n < 10 ? n : n % 10 + sumDigits(Math.floor(n / 10)); }",
    "binary_search": (
        "function binarySearch(arr, target) { let lo = 0, hi = arr.length - 1;"
        " while (lo <= hi) { const mid = (lo + hi) >> 1;"
        " if (arr[mid] === target) return mid; if (arr[mid] < target) lo = mid + 1; else hi = mid - 1; }"
        " return -1; }"
    ),
    "flatten_depth": (
        "function flattenDepth(arr, depth) { if (depth === 0) return arr;"
        " return arr.reduce((acc, v) => acc.concat(Array.isArray(v) ? flattenDepth(v, depth - 1) : [v]), []); }"
    ),
    "climb_stairs": (
        "function climbStairs(n) { let a = 1, b = 1;"
        " for (let i = 2; i <= n; i++) [a, b] = [b, a + b]; return b; }"
    ),
    "max_subarray": (
        "function maxSubarray(arr) { let best = arr[0], cur = arr[0];"
        " for (let i = 1; i < arr.length; i++) { cur = Math.max(arr[i], cur + arr[i]);"
        " best = Math.max(best, cur); } return best; }"
    ),
    "is_balanced": (
        "function isBalanced(s) { const m = {')': '(', ']': '[', '}': '{'}; const st = [];"
        " for (const c of s) { if ('([{'.includes(c)) st.push(c);"
        " else if (c in m && st.pop() !== m[c]) return false; } return st.length === 0; }"
    ),
    "longest_common_prefix": (
        "function longestCommonPrefix(strs) { if (!strs.length) return '';"
        " const s = strs.slice().sort(); const a = s[0], b = s[s.length - 1]; let i = 0;"
        " while (i < a.length && a[i] === b[i]) i++; return a.slice(0, i); }"
    ),
    "group_anagrams": (
        "function groupAnagrams(strs) { const m = {};"
        " for (const s of strs) { const k = s.split('').sort().join(''); (m[k] = m[k] || []).push(s); }"
        " return Object.values(m).map(g => g.sort()).sort((a, b) => a[0].localeCompare(b[0])); }"
    ),
    "matrix_diagonal_sum": (
        "function diagonalSum(matrix) { const n = matrix.length; let s = 0;"
        " for (let i = 0; i < n; i++) s += matrix[i][i] + matrix[i][n - 1 - i];"
        " if (n % 2 === 1) s -= matrix[(n - 1) / 2][(n - 1) / 2]; return s; }"
    ),
    "word_frequency": (
        "function wordFrequency(s) { const f = {};"
        " for (const w of s.toLowerCase().split(' ')) f[w] = (f[w] || 0) + 1; return f; }"
    ),
}
