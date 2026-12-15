# Deals summary for 2026-12-15

_Watchlist for further research only, **not buy/sell advice**. Built from NSE block and bulk deals; MF, insurance and FII count as institutions; churn and related-party trades are left out. Whether the score has meant anything: see [backtest.md](backtest.md)._

## Top accumulation stocks

| # | stock | score | why |
|---:|---|---:|---|
| 1 | **MEESHO** Meesho Limited | 80 | 33 institutions (MOTILAL OSWAL MUTUAL FUND; SOCIETE GENERALE - ODI; GOVERNMENT OF SINGAPORE) net bought Rs 2,309 cr (1.91% of the company) in the last 20 trading days; HDFC MUTUAL FUND bought on 2 different days; sellers: mostly Promoter/PE-VC; delivery 49%. |
| 2 | **PAYTM** One 97 Communications Ltd | 72 | 21 institutions (SOCIETE GENERALE - ODI; MORGAN STANLEY ASIA SINGAPORE PTE; SOCIETE GENERALE) net bought Rs 1,758 cr (1.61% of the company) in the last 20 trading days; GOLDMAN SACHS BANK EUROPE SE bought on 2 different days; sellers: mostly FII; delivery 39%. |
| 3 | **ALKEM** Alkem Laboratories Ltd. | 71 | 5 institutions (ICICI PRUDENTIAL MUTUAL FUND; NIPPON INDIA MUTUAL FUND; HDFC MUTUAL FUND) net bought Rs 484 cr (0.80% of the company) in the last 20 trading days; HDFC MUTUAL FUND bought on 2 different days; sellers: mostly Other corporate; delivery 45%. |
| 4 | **CORONA** CORONA Remedies Limited | 68 | 6 institutions (AXIS MUTUAL FUND; HDFC MUTUAL FUND; INVESCO MUTUAL FUND) net bought Rs 740 cr (5.46% of the company) in the last 20 trading days; sellers: mostly Other corporate; delivery 36%. |
| 5 | **MPHASIS** MphasiS Limited | 67 | 22 institutions (ICICI PRUDENTIAL MUTUAL FUND; SOCIETE GENERALE; EDELWEISS MUTUAL FUND) net bought Rs 4,731 cr (10.10% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 34%. |
| 6 | **ITCHOTELS** ITC Hotels Limited | 66 | 24 institutions (FRANKLIN TEMPLETON MUTUAL FUND; MOTILAL OSWAL MUTUAL FUND; GOVERNMENT OF SINGAPORE) net bought Rs 2,147 cr (5.69% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 24%. |
| 7 | **SCHAEFFLER** Schaeffler India Ltd | 66 | 38 institutions (SBI MUTUAL FUND; ICICI PRUDENTIAL MUTUAL FUND; MIRAE ASSET MUTUAL FUND) net bought Rs 2,834 cr (5.19% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 27%. |
| 8 | **GROWW** Billionbrains Garage Vn L | 62 | 19 institutions (KOTAK MAHINDRA MUTUAL FUND; SOCIETE GENERALE; BLACKROCK EMERGING MARKETS FUND INC) net bought Rs 1,433 cr (1.04% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 41%. |
| 9 | **PIIND** PI Industries Ltd | 61 | 2 institutions (INTEGRATED CORE STRATEGIES ASIA PTE LIMITED; SOCIETE GENERALE) net bought Rs 497 cr (2.01% of the company) in the last 20 trading days; sellers: none in block/bulk deals; delivery 56%. |
| 10 | **IGIL** Intl Gemological Inst Ltd | 57 | 5 institutions (OLD BRIDGE MUTUAL FUND; CITIGROUP GLOBAL MARKETS SINGAPORE PTE LIMITED; ASHOKA INDIA EQUITY INVESTMENT TRUST PLC) net bought Rs 205 cr (1.14% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 25%. |

_Full top 20: `data/signals/watchlist.csv`._

## Exits being absorbed

Promoters, PE / VC funds or others selling while institutions bought, last 5 trading days:

| date | stock | sold by | sold (Rs cr) | institutions bought (Rs cr) | buyers |
|---|---|---|---:|---:|---:|
| 2026-12-10 | **MPHASIS** | Promoter/PE-VC: BCP TOPCO IX PTE. LTD. (5544.6 cr) | 5,545 | 4,731 | 22 |
| 2026-12-09 | **PAYTM** | Promoter/PE-VC: SAIF III MAURITIUS COMPANY LIMITED (1307.6 cr); SAIF PARTNERS INDIA IV LIMITED (555.1 cr); ELEVATION CAPITAL V FII HOLDINGS LIMITED (136.9 cr) | 2,000 | 1,972 | 12 |
| 2026-12-10 | **MEESHO** | Promoter/PE-VC: ELEVATION CAPITAL V LIMITED (932.8 cr); PEAK XV PARTNERS INVESTMENTS V (932.8 cr) | 1,866 | 1,454 | 20 |
| 2026-12-14 | **POONAWALLA** | Individual/HUF: MAYANK PODDAR (252.5 cr) | 252 | 52 | 1 |
| 2026-12-15 | **POONAWALLA** | Individual/HUF: MAYANK PODDAR (252.5 cr) | 252 | 52 | 1 |

## Data-quality warnings

- Latest day(s) 2026-12-15 come from NSE's same-day list; they are re-checked against official history over the next days.
- 1 weekday(s) with no deals and no known holiday: 2025-12-25 (see date_gaps.csv).
- 271 stock(s) use NSE prices not adjusted for splits / bonuses; their returns can jump.
- 79% of the latest day's deal value was churn (prop / algo / brokers / round trips) and was left out.
- Big investors labelled by keyword guess only (add them to config/investor_map.csv): ADANI INFRA INDIA LIMITED → Group entity; ARDOUR INVESTMENT HOLDING LIMITED → Other corporate; SAMAYAT SERVICES LLP → Other corporate; GRT STRATEGIC VENTURES LLP → Other corporate; SILVERLEAF CAPITAL SERVICES PRIVATE LIMITED → Other corporate.
