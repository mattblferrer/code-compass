# CodeCompass Pattern List

The fixed pattern list for R-01. The descriptions are the text of the beginner hint in R-27, so they say when a pattern applies without giving a solution. Family groups related patterns in the dashboard's list of all patterns. Tier shows how much ground a pattern covers, not how hard it is, and sets how quickly its score rises: 40% per attempt for narrow, 30% for normal, and 20% for broad. Core patterns are always active. Advanced patterns are off until the user turns them on or marks one as a target (R-32). Quant patterns work the same way under their own setting (R-62), and so do security patterns (R-64).

The last two columns show where each pattern comes from. "Interview lists" names the matching NeetCode or LeetCode topic. "Codeforces tags" names the tags to map from when building the catalog or looking up a problem (R-33, R-35). A dash means there is no direct match.

## Core patterns

| # | Pattern | Tier | Family | Description | Interview lists | Codeforces tags |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Arrays and Hashing | Normal | Arrays and strings | Use a hash map or set to count items or look them up in constant time. | NeetCode: Arrays & Hashing | - |
| 2 | Prefix Sums | Narrow | Arrays and strings | Precompute running totals so range totals can be answered quickly. | LeetCode: Prefix Sum | - |
| 3 | Two Pointers | Normal | Arrays and strings | Move two indices through a sequence, often from both ends, to avoid checking every pair. | NeetCode: Two Pointers | two pointers |
| 4 | Sliding Window | Normal | Arrays and strings | Keep a contiguous range and grow or shrink it as you scan. | NeetCode: Sliding Window | two pointers |
| 5 | Stack | Normal | Stacks, lists, and heaps | Use last-in, first-out order to track nested or unfinished items. | NeetCode: Stack | data structures |
| 6 | Monotonic Stack and Queue | Normal | Stacks, lists, and heaps | Keep items in sorted order to find the next greater or smaller value, or a window's extreme. | NeetCode: Stack | data structures |
| 7 | Linked List | Normal | Stacks, lists, and heaps | Rewire nodes in place, often with a dummy head or fast and slow pointers. | NeetCode: Linked List | - |
| 8 | Binary Search | Normal | Searching and ordering | Halve a sorted range or a yes-or-no answer space on each step. | NeetCode: Binary Search | binary search |
| 9 | Sorting | Normal | Searching and ordering | Put items in a useful order first so the rest of the problem becomes simpler. | LeetCode: Sorting | sortings |
| 10 | Intervals | Normal | Searching and ordering | Sort ranges by an endpoint, then merge them or check for overlaps. | NeetCode: Intervals | greedy, sortings |
| 11 | Heap | Normal | Stacks, lists, and heaps | Use a priority queue to get the current smallest or largest item repeatedly. | NeetCode: Heap / Priority Queue | data structures |
| 12 | Tree Traversal | Normal | Trees | Visit nodes depth-first or level by level, combining results from children. | NeetCode: Trees | trees, dfs and similar |
| 13 | Binary Search Trees | Narrow | Trees | Use the ordering of left and right subtrees to guide the search. | NeetCode: Trees | trees |
| 14 | Trie | Narrow | Trees | Store strings in a prefix tree to share common prefixes. | NeetCode: Tries | strings, data structures |
| 15 | Backtracking and Brute Force | Normal | Recursion and DP | Try the possible choices, undoing each one and cutting off dead ends. | NeetCode: Backtracking | brute force |
| 16 | Graph Traversal | Broad | Graphs | Explore connected nodes with BFS or DFS while tracking what has been visited. | NeetCode: Graphs | graphs, dfs and similar |
| 17 | Topological Sort | Narrow | Graphs | Order the nodes of a directed graph so dependencies come first. | NeetCode: Graphs | graphs |
| 18 | Union-Find | Narrow | Graphs | Merge groups and check whether two items are in the same group. | NeetCode: Graphs | dsu |
| 19 | Shortest Paths | Normal | Graphs | Find minimum-cost routes through a weighted graph. | NeetCode: Advanced Graphs | shortest paths |
| 20 | Minimum Spanning Tree | Narrow | Graphs | Connect all nodes at the lowest total edge cost. | NeetCode: Advanced Graphs | - |
| 21 | 1-D Dynamic Programming | Broad | Recursion and DP | Build an answer from smaller answers along a single index. | NeetCode: 1-D Dynamic Programming | dp |
| 22 | 2-D Dynamic Programming | Broad | Recursion and DP | Build an answer from smaller answers over two indices, such as a grid or two strings. | NeetCode: 2-D Dynamic Programming | dp |
| 23 | Greedy | Broad | Searching and ordering | Make the locally best choice at each step, after checking that doing so is safe. | NeetCode: Greedy | greedy |
| 24 | Bit Manipulation | Normal | Math and bits | Use binary operations on the bits of a number. | NeetCode: Bit Manipulation | bitmasks |
| 25 | Math | Normal | Math and bits | Find a formula or numeric property that replaces simulating the process. | NeetCode: Math & Geometry | math |
| 26 | Strings | Normal | Arrays and strings | Process characters directly, for example by parsing or comparing. | LeetCode: String | strings |
| 27 | Simulation and Implementation | Normal | Implementation and design | Carry out the described process carefully, step by step. | LeetCode: Simulation | implementation, schedules |
| 28 | Data Structure Design | Normal | Implementation and design | Combine structures to support the required operations efficiently. | LeetCode: Design | data structures |

## Advanced patterns

| # | Pattern | Tier | Family | Description | Interview lists | Codeforces tags |
| --- | --- | --- | --- | --- | --- | --- |
| 29 | Number Theory | Normal | Math and bits | Use divisibility, primes, greatest common divisors, or modular arithmetic. | - | number theory |
| 30 | Chinese Remainder Theorem | Narrow | Math and bits | Combine conditions on remainders for coprime or related moduli. | - | chinese remainder theorem |
| 31 | Combinatorics | Normal | Math and bits | Count arrangements with formulas rather than listing them. | - | combinatorics |
| 32 | Probability and Expected Value | Normal | Math and bits | Calculate chances or averages, often using linearity of expectation. | - | probabilities |
| 33 | Game Theory | Normal | Math and bits | Reason about winning and losing positions under optimal play. | - | games |
| 34 | Geometry | Normal | Math and bits | Work with points, lines, and shapes, often using cross products. | NeetCode: Math & Geometry | geometry |
| 35 | Matrices and Matrix Exponentiation | Normal | Math and bits | Express a repeated transition as a matrix, then raise it to a power. | - | matrices |
| 36 | FFT and NTT | Normal | Math and bits | Multiply polynomials or compute convolutions faster than quadratic time. | - | fft |
| 37 | Constructive Algorithms | Broad | Implementation and design | Build any valid answer directly from a pattern you can prove works. | - | constructive algorithms |
| 38 | Divide and Conquer | Normal | Searching and ordering | Split the input, solve each part, and combine the results. | LeetCode: Divide and Conquer | divide and conquer |
| 39 | Meet in the Middle | Narrow | Searching and ordering | Split the search space in half and combine the two lists of results. | - | meet-in-the-middle |
| 40 | Ternary Search | Narrow | Searching and ordering | Narrow in on the peak or valley of a function with a single turning point. | - | ternary search |
| 41 | Segment Tree and Fenwick Tree | Normal | Trees | Answer range queries and handle updates in logarithmic time. | LeetCode: Segment Tree, Binary Indexed Tree | data structures |
| 42 | Tree DP | Normal | Recursion and DP | Compute a value for each subtree from the values of its children. | - | trees, dp |
| 43 | Bitmask DP | Normal | Recursion and DP | Use a set of chosen items, stored as bits, as the dynamic programming state. | LeetCode: Bitmask | - |
| 44 | Lowest Common Ancestor and Tree Queries | Normal | Trees | Answer questions about paths between tree nodes after preprocessing. | - | trees |
| 45 | String Hashing | Narrow | Arrays and strings | Compare substrings quickly using rolling or polynomial hashes. | LeetCode: Rolling Hash | hashing |
| 46 | String Matching | Normal | Arrays and strings | Find occurrences of a pattern using prefix information, as in KMP or the Z-function. | LeetCode: String Matching | strings |
| 47 | Suffix Structures | Normal | Arrays and strings | Use suffix arrays or automata to answer questions about substrings. | LeetCode: Suffix Array | string suffix structures |
| 48 | Strongly Connected Components and Bridges | Normal | Graphs | Find a graph's tightly linked groups or its critical connections. | - | graphs, dfs and similar |
| 49 | Max Flow and Min Cut | Normal | Graphs | Model limits as edge capacities and find the most that can pass through. | - | flows |
| 50 | Bipartite Matching | Narrow | Graphs | Pair items from two groups so as many as possible are matched. | - | graph matchings |
| 51 | 2-SAT | Narrow | Graphs | Express either-or constraints as a graph on true and false choices. | - | 2-sat |
| 52 | Interactive Problems | Normal | Implementation and design | Ask the judge questions and narrow down the answer within a query limit. | - | interactive |
| 53 | Expression Parsing | Normal | Implementation and design | Evaluate or process nested expressions according to their structure. | - | expression parsing |
| 54 | JavaScript | Normal | Implementation and design | Use closures, promises, and prototypes to build small utilities in JavaScript. | NeetCode: JavaScript | - |

## Quant patterns

Probability, statistics, and puzzle patterns for quant interviews (R-62). They are off until the user turns them on or marks one as a target, and their problems have their own list and current level. "Source topics" names the topic each source files such questions under; it is a starting point for a question's patterns, as a site's topic is for coding problems.

| # | Pattern | Tier | Family | Description | Source topics |
| --- | --- | --- | --- | --- | --- |
| 55 | Counting and Symmetry | Normal | Probability | Count equally likely outcomes, or use symmetry to see that several cases must have the same chance. | OpenQuant: Probability, Discrete Math |
| 56 | Conditional Probability and Bayes | Normal | Probability | Update a chance after learning something, by keeping only the outcomes that fit what you know. | OpenQuant: Probability |
| 57 | Expected Value and Linearity | Broad | Probability | Split a total into simple pieces and add their expected values, even when the pieces depend on each other. | OpenQuant: Probability |
| 58 | Recursion on States | Normal | Probability | Write the answer from the current state in terms of the answers one step later. | OpenQuant: Probability |
| 59 | Random Walks and Stopping | Narrow | Probability | Follow a running total that moves up or down at random until it reaches a boundary. | OpenQuant: Probability |
| 60 | Geometric Probability | Narrow | Probability | Turn the chance into a ratio of lengths, areas, or volumes. | OpenQuant: Probability |
| 61 | Distributions and Order Statistics | Normal | Probability | Recognize a standard distribution, or reason about the smallest, largest, or k-th of several random values. | OpenQuant: Probability, Statistics |
| 62 | Estimation and Inference | Normal | Statistics | Estimate an unknown quantity from data, and say how sure you can be. | OpenQuant: Statistics, Machine Learning |
| 63 | Correlation and Regression | Narrow | Statistics | Relate two random quantities through how they vary together, or fit one as a line in the other. | OpenQuant: Statistics, Machine Learning |
| 64 | Betting and Fair Prices | Normal | Decisions and games | Price a bet at its expected value, then decide whether to take it at the odds offered. | OpenQuant: Probability, Finance |
| 65 | Kelly and Bankroll | Narrow | Decisions and games | Choose what share of your money to stake when the same favorable bet repeats. | OpenQuant: Finance |
| 66 | Optimal Stopping | Narrow | Decisions and games | Decide when to stop and keep what you have by comparing it with the expected value of going on. | OpenQuant: Probability |
| 67 | Game Strategy | Normal | Decisions and games | Find the best move by assuming the other player also plays their best, often working back from the end. | OpenQuant: Brainteaser |
| 68 | Logic and Brainteasers | Broad | Puzzles and math | Reason step by step from what each person knows, or from what each test rules out. | OpenQuant: Brainteaser; Nigel Coldwell |
| 69 | Invariants and Parity | Narrow | Puzzles and math | Find a quantity that never changes, or changes in a fixed way, to show what can or cannot happen. | OpenQuant: Brainteaser, Discrete Math |
| 70 | Fermi Estimation | Narrow | Puzzles and math | Estimate a large unknown number by breaking it into factors you can guess. | Nigel Coldwell |
| 71 | Series and Calculus | Narrow | Puzzles and math | Sum an endless series, or integrate, to total up a continuous or never-ending process. | OpenQuant: Discrete Math, Probability |
| 72 | Linear Algebra | Narrow | Puzzles and math | Describe a linear system with matrices, eigenvalues, or projections. | OpenQuant: Statistics, Machine Learning |
| 73 | Options and No-Arbitrage | Narrow | Finance | Price a payoff by building a portfolio that copies it, so no risk-free profit is possible. | OpenQuant: Finance |

## Security patterns

Capture-the-flag (CTF) patterns for security interviews (R-64): cryptography, binary exploitation, reverse engineering, web, forensics, and general skills. They are off until the user turns them on or marks one as a target, and their problems have their own list and current level. "Source categories" names the category or topic each source files such challenges under; like a site's topic for coding problems, it is a starting point for a challenge's patterns. Each challenge's patterns were then checked against a public solution or the challenge itself (`docs/rules.md`, Security challenges), so a challenge can have a pattern its category does not suggest.

| # | Pattern | Tier | Family | Description | Source categories |
| --- | --- | --- | --- | --- | --- |
| 74 | Encodings and Classical Ciphers | Narrow | Cryptography | Recognize an encoding or an old cipher, such as Base64 or a shift cipher, and undo it. | CryptoHack: Encoding, Data Formats; Cryptopals: Set 1; pwn.college: Cryptography |
| 75 | XOR and Stream Ciphers | Normal | Cryptography | Use the fact that XOR with the same key twice cancels out to undo a reused or predictable keystream. | CryptoHack: XOR, Stream Ciphers, One Time Pad, LFSR; Cryptopals: Sets 1, 3, 4, and 7; pwn.college: Cryptography |
| 76 | Block Cipher Modes and Padding | Normal | Cryptography | Attack how a block cipher is used, such as repeated ECB blocks, CBC bit flips, or padding errors, rather than the cipher itself. | CryptoHack: Symmetric Ciphers, Cloud; Cryptopals: Sets 1 to 4, 7, and 8; pwn.college: Cryptography, Integrated Security |
| 77 | Modular Arithmetic and RSA | Broad | Cryptography | Break a scheme built on modular arithmetic through small, shared, or badly chosen values. | CryptoHack: Mathematics, RSA, Data Formats, Secret Sharing Schemes, Cloud; Cryptopals: Sets 5, 6, and 8; pwn.college: Cryptography |
| 78 | Diffie-Hellman and Elliptic Curves | Normal | Cryptography | Exploit weak groups, bad parameters, or reused secrets in a key exchange or a curve-based scheme. | CryptoHack: Diffie-Hellman, Elliptic Curves, ElGamal; Cryptopals: Sets 5 and 8; pwn.college: Cryptography |
| 79 | Hashes and MACs | Narrow | Cryptography | Exploit how a hash or message authentication code is built, for example by extending a message or finding a collision. | CryptoHack: Hash Functions, Authenticated Encryption, JSON Web Tokens; Cryptopals: Sets 4, 5, 7, and 8; pwn.college: Cryptography |
| 80 | Lattices and Advanced Crypto | Narrow | Cryptography | Turn the secret into a short vector or similar structure that a known algorithm can find, as in lattice, isogeny, or zero-knowledge schemes. | CryptoHack: Lattices, Isogenies, ZKPs; Cryptopals: Set 8 |
| 81 | Randomness and PRNGs | Narrow | Cryptography | Predict or recover values from a weak random number generator or a reused nonce. | CryptoHack: PRNGs, LFSR; Cryptopals: Sets 3, 6, and 8 |
| 82 | Stack Overflows and ROP | Normal | Binary exploitation | Write past a buffer to overwrite a return address, then chain pieces of existing code to take control. | pwn.college: Binary Exploitation, Return Oriented Programming, Program Security, Program Exploitation, Integrated Security |
| 83 | Format Strings | Narrow | Binary exploitation | Read or write memory through a format specifier that the program passes along unchecked. | pwn.college: Format String Exploits |
| 84 | Heap Exploitation | Normal | Binary exploitation | Corrupt the memory allocator's bookkeeping, through a use-after-free or an overflow, to gain a write. | pwn.college: Dynamic Allocator Misuse, Dynamic Allocator Exploitation, Exploitation Primitives, File Struct Exploits |
| 85 | Shellcode and Sandboxes | Narrow | Binary exploitation | Write small machine code that runs under tight byte or system-call limits, or escape a sandbox. | pwn.college: Binary Exploitation, Program Security, Program Exploitation, Sandboxing, Kernel Security, System Exploitation |
| 86 | Race Conditions | Narrow | Binary exploitation | Win the gap between a check and the action that relies on it, by making two things happen at once. | pwn.college: Race Conditions; PortSwigger: Race conditions |
| 87 | Kernel Exploitation | Narrow | Binary exploitation | Abuse a bug in the operating system's kernel or in how the processor runs code to gain control of the whole machine. | pwn.college: Kernel Security, Kernel Exploitation, Microarchitecture Exploitation, System Exploitation |
| 88 | Static Reversing | Broad | Reverse engineering | Read disassembled or decompiled code to work out what input the program expects. | pwn.college: Reverse Engineering |
| 89 | Dynamic Analysis and Debugging | Normal | Reverse engineering | Run the program under a debugger or tracer and watch its state, instead of reading all of its code. | pwn.college: Reverse Engineering |
| 90 | Obfuscation and Bytecode | Narrow | Reverse engineering | Undo packing, obfuscation, or a custom virtual machine to reach the real logic. | pwn.college: Reverse Engineering (Yan85), Program Exploitation |
| 91 | Injection | Broad | Web | Make input cross over into code, such as SQL, shell commands, or a template, because it is not escaped. | PortSwigger: SQL injection, OS command injection, Server-side template injection, NoSQL injection, Web LLM attacks; pwn.college: Web Security |
| 92 | Cross-Site Scripting and Client-Side | Normal | Web | Make a victim's browser run your script or send a request on their behalf. | PortSwigger: Cross-site scripting, CSRF, Clickjacking, DOM-based vulnerabilities, CORS, WebSockets, Prototype pollution (client-side); pwn.college: Web Security |
| 93 | Authentication and Access Control | Normal | Web | Reach data or actions you should not, by abusing how logins, sessions, tokens, or permission checks work. | PortSwigger: Authentication, Access control, JWT, OAuth authentication, Business logic vulnerabilities, Information disclosure, API testing, GraphQL, MCP; pwn.college: Access Control; CryptoHack: JSON Web Tokens |
| 94 | Server-Side Request and File Bugs | Normal | Web | Make the server fetch, read, parse, or write something it should not, as in SSRF, path traversal, XXE, file upload, or deserialization. | PortSwigger: SSRF, XXE, Path traversal, File upload vulnerabilities, Insecure deserialization, HTTP request smuggling, Web cache poisoning, Web cache deception, HTTP Host header attacks, Prototype pollution (server-side); pwn.college: Web Security, Integrated Security |
| 95 | File Formats and Steganography | Normal | Forensics | Find data hidden in a file's structure, its metadata, or its pixels. | pwn.college: Reverse Engineering (Cows and Bulls) |
| 96 | Network Captures | Narrow | Forensics | Work out what happened from captured or intercepted network traffic. | pwn.college: Intercepting Communication; CryptoHack: TLS Part 1 |
| 97 | Disk and Memory Forensics | Narrow | Forensics | Recover files, history, or secrets from a disk image or a memory dump. | - |
| 98 | Linux and Command Line | Narrow | General skills | Use shell tools, file permissions, and pipes to find or read what you need. | pwn.college: Linux Luminarium, Access Control |
| 99 | Scripting and Automation | Normal | General skills | Write a script that talks to a service or repeats a step many times, faster than doing it by hand. | CryptoHack: Introduction; pwn.college: Intercepting Communication, Integrated Security |

A dash means no included source has such challenges yet (`docs/rules.md`, Security challenges), so that pattern holds only custom problems for now.

## Codeforces tags that need care

- **Not mapped:** `*special` and `communication`, which describe the problem format or contest rather than a technique.
- **Too broad to map automatically:** `data structures`, `graphs`, `dfs and similar`, `math`, `trees`, `strings`, `dp`, and `two pointers` each match more than one pattern, so these problems need a person to choose the pattern. The unreviewed reserve (R-37) is the exception: there, a problem with only broad tags gets a default pattern for each, as listed in `docs/rules.md`.
- **Pairs:** Tree DP needs both of its listed tags at once. `docs/rules.md` (Catalog sources) gives the full picking rule, including which pattern a shared tag is picked for.
- **No tag mapping:** Minimum Spanning Tree and Bitmask DP have no Codeforces tags. Checked against the editorials in the open-r1/codeforces dataset on 2026-11-10, `graphs` with `dsu` meant a spanning tree in 28 of 134 problems (21%), and `bitmasks` with `dp` meant a DP over masks in 71 of 166 (43%, and only 59% even at rating 2400 and above). `trees` with `dp` meant tree DP in 182 of 224 (81%), so that pair stays.
