# Deals summary for 2026-12-15

_Watchlist for further research only, **not buy/sell advice**. Built from NSE block and bulk deals; MF, insurance and FII count as institutions; churn and related-party trades are left out. Whether the score has meant anything: see [backtest.md](backtest.md)._

## Top accumulation stocks

| # | stock | score | why |
|---:|---|---:|---|
| 1 | **MEESHO** Meesho Limited | 80 | 33 institutions (MOTILAL OSWAL MUTUAL FUND; SOCIETE GENERALE - ODI; GOVERNMENT OF SINGAPORE) net bought Rs 3,285 cr (2.72% of the company) in the last 20 trading days; HDFC MUTUAL FUND bought on 2 different days; sellers: mostly Promoter/PE-VC; delivery 46%. |
| 2 | **PAYTM** One 97 Communications Ltd | 72 | 21 institutions (SOCIETE GENERALE - ODI; MORGAN STANLEY ASIA SINGAPORE PTE; SOCIETE GENERALE) net bought Rs 1,758 cr (1.61% of the company) in the last 20 trading days; GOLDMAN SACHS BANK EUROPE SE bought on 2 different days; sellers: mostly FII; delivery 39%. |
| 3 | **ALKEM** Alkem Laboratories Ltd. | 71 | 5 institutions (ICICI PRUDENTIAL MUTUAL FUND; NIPPON INDIA MUTUAL FUND; HDFC MUTUAL FUND) net bought Rs 484 cr (0.80% of the company) in the last 20 trading days; HDFC MUTUAL FUND bought on 2 different days; sellers: mostly Other corporate; delivery 45%. |
| 4 | **CORONA** CORONA Remedies Limited | 68 | 6 institutions (AXIS MUTUAL FUND; HDFC MUTUAL FUND; INVESCO MUTUAL FUND) net bought Rs 740 cr (5.46% of the company) in the last 20 trading days; sellers: mostly Other corporate; delivery 36%. |
| 5 | **MPHASIS** MphasiS Limited | 67 | 22 institutions (ICICI PRUDENTIAL MUTUAL FUND; SOCIETE GENERALE; EDELWEISS MUTUAL FUND) net bought Rs 4,731 cr (10.10% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 34%. |
| 6 | **SCHAEFFLER** Schaeffler India Ltd | 66 | 22 institutions (SBI MUTUAL FUND; ICICI PRUDENTIAL MUTUAL FUND; MIRAE ASSET MUTUAL FUND) net bought Rs 2,450 cr (4.49% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 27%. |
| 7 | **ITCHOTELS** ITC Hotels Limited | 66 | 24 institutions (FRANKLIN TEMPLETON MUTUAL FUND; MOTILAL OSWAL MUTUAL FUND; GOVERNMENT OF SINGAPORE) net bought Rs 2,147 cr (5.69% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 24%. |
| 8 | **GROWW** Billionbrains Garage Vn L | 62 | 19 institutions (KOTAK MAHINDRA MUTUAL FUND; SOCIETE GENERALE; BLACKROCK EMERGING MARKETS FUND INC) net bought Rs 1,433 cr (1.04% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 41%. |
| 9 | **IGIL** Intl Gemological Inst Ltd | 57 | 5 institutions (OLD BRIDGE MUTUAL FUND; CITIGROUP GLOBAL MARKETS SINGAPORE PTE LIMITED; ASHOKA INDIA EQUITY INVESTMENT TRUST PLC) net bought Rs 205 cr (1.14% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 25%. |
| 10 | **LENSKART** Lenskart Solutions Ltd | 54 | 3 institutions (GOLDMAN SACHS INVESTMENTS MAURITIUS I LIMITED; SOCIETE GENERALE - ODI; GOLDMAN SACHS BANK EUROPESE-ODI) net bought Rs 921 cr (0.73% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 58%. |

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

- 10 recent day(s) may be incomplete (NSE list cut at 70 rows): 2026-11-23, 2026-11-25, 2026-11-26, 2026-11-27, 2026-11-30.
- Latest day(s) 2026-12-15 come from NSE's same-day list; they are re-checked against official history over the next days.
- 47 stock(s) use NSE prices not adjusted for splits / bonuses; their returns can jump.
- 79% of the latest day's deal value was churn (prop / algo / brokers / round trips) and was left out.
- Big investors labelled by keyword guess only (add them to config/investor_map.csv): RESILIENT ASSET MANAGEMENT B V → FII; NIRMAL BHANWARLAL JAIN → Individual/HUF; RAKESH CHOPDAR → Individual/HUF; GRASIM INDUSTRIES LIMITED → Other corporate; CITIGROUP GLOBAL MARKETS MAURITIUS PRIVATE LIMITED → FII.
