## Discovery (state_id=33)

### A: active crops at state level (last 14 days)
- 453 requests, 0 failed, **84** crops active

### W: how big a window works?

| scope | crop | days | rows | secs | result |
|---|---|---|---|---|---|
| state | Maize | 365 | 336 | 1.6 | ok |
| state | Maize | 1095 | 1000 | 1.1 | ok |
| state | Maize | 1825 | 1727 | 0.9 | ok |
| state | Maize | 3650 | 3537 | 1.1 | ok |
| state | Maize | 7665 | 7035 | 1.0 | ok |
| district | Ginger (Green) | 365 | 338 | 1.5 | ok |
| district | Ginger (Green) | 1095 | 469 | 0.5 | ok |
| district | Ginger (Green) | 1825 | 469 | 1.0 | ok |
| district | Ginger (Green) | 3650 | 469 | 1.0 | ok |
| district | Ginger (Green) | 7665 | 469 | 1.0 | ok |

### D: which (district, crop) pairs have data (last 14 days)

- 2688 requests, 1 failed, 2687 answered
- **1681 active pairs** (62.6% of answered)
- Median rows per active pair in the window: 13

| district | active crops |
|---|---|
| Salem | 74 |
| Coimbatore | 71 |
| Madurai | 71 |
| Vellore | 69 |
| Krishnagiri | 68 |
| Tiruvannamalai | 67 |
| Kancheepuram | 66 |
| Namakkal | 63 |
| Viluppuram | 62 |
| Theni | 62 |
| Tiruchirappalli | 60 |
| Erode | 60 |
| Thanjavur | 59 |
| Dharmapuri | 58 |
| Tirunelveli | 57 |
| Thoothukkudi | 57 |
| Dindigul | 56 |
| The Nilgiris | 55 |
| Pudukkottai | 54 |
| Nagapattinam | 51 |
| Thiruvarur | 50 |
| Virudhunagar | 49 |
| Kanniyakumari | 49 |
| Perambalur | 47 |
| Karur | 47 |
| Cuddalore | 46 |
| Sivaganga | 44 |
| Ramanathapuram | 41 |
| Thiruvallur | 38 |
| Ariyalur | 30 |

- Crops present in the most districts: Onion Green (30), Ashgourd (30), Bhindi (Ladies Finger) (30), Coriander (Leaves) (30), Onion (30), Bottle gourd (30), Lemon (30), Amaranthus (30), Banana - Green (30), Coconut (30), Snake gourd (30), Cabbage (30), Radish (30), Mint (Pudina) (30), Chow Chow (30)

Request time: median 1.0s, max 60.1s

_'Active' means data in the 14-day window ending 2025-10-30. A failed request is not the same as 'no data'._

Largest window answered quickly: {'state': 7665, 'district': 7665}
