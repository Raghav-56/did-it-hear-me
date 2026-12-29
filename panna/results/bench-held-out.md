# bench.py run held-out, 29 Dec 2026, on the real Sarvam

First run on the held-out pages, on main at 8e7b5a9 (matching code unchanged since). Spent about Rs 168. 8 calls hit a rate limit (429) and were retried; no page failed.

| | Readings | Good words | Wrongly flagged | Slips | Caught |
| --- | ---: | ---: | ---: | ---: | ---: |
| plain, none | 44 | 2340 | 25 (1.1%) |  |  |
| Hindi | 20 | 1228 | 1 (0.1%) | 52 | 40 (77%) |
| all | 220 | 11208 | 132 (1.2%) | 492 | 448 (91%) |
| slips, none | 44 | 2094 | 26 (1.2%) | 246 | 224 (91%) |
| stumbles, none | 44 | 2340 | 26 (1.1%) |  |  |
| plain, hiss | 22 | 1170 | 14 (1.2%) |  |  |
| plain, talking | 22 | 1170 | 13 (1.1%) |  |  |
| slips, hiss | 22 | 1047 | 14 (1.3%) | 123 | 112 (91%) |
| slips, talking | 22 | 1047 | 14 (1.3%) | 123 | 112 (91%) |
| Bengali | 20 | 986 | 8 (0.8%) | 44 | 36 (82%) |
| Marathi | 20 | 926 | 12 (1.3%) | 44 | 40 (91%) |
| Telugu | 20 | 840 | 2 (0.2%) | 40 | 36 (90%) |
| Tamil | 20 | 940 | 58 (6.2%) | 40 | 40 (100%) |
| Gujarati | 20 | 1066 | 3 (0.3%) | 44 | 40 (91%) |
| Kannada | 20 | 930 | 11 (1.2%) | 40 | 36 (90%) |
| Malayalam | 20 | 930 | 31 (3.3%) | 40 | 36 (90%) |
| Punjabi | 20 | 1238 | 1 (0.1%) | 52 | 48 (92%) |
| Odia | 20 | 946 | 0 (0.0%) | 44 | 44 (100%) |
| English | 20 | 1178 | 5 (0.4%) | 52 | 52 (100%) |
