# Deals summary for 2026-12-22

_Watchlist for further research only, **not buy/sell advice**. Built from NSE block and bulk deals; MF, insurance and FII count as institutions; churn and related-party trades are left out. Whether the score has meant anything: see [backtest.md](backtest.md)._

## Top accumulation stocks

| # | stock | score | why |
|---:|---|---:|---|
| 1 | **MEESHO** Meesho Limited | 80 | 33 institutions (MOTILAL OSWAL MUTUAL FUND; SOCIETE GENERALE - ODI; GOVERNMENT OF SINGAPORE) net bought Rs 2,309 cr (1.91% of the company) in the last 20 trading days; HDFC MUTUAL FUND bought on 2 different days; sellers: mostly Promoter/PE-VC; delivery 49%. |
| 2 | **LENSKART** Lenskart Solutions Ltd | 79 | 12 institutions (MORGAN STANLEY ASIA SINGAPORE PTE; SOCIETE GENERALE; AXIS MUTUAL FUND) net bought Rs 1,803 cr (1.46% of the company) in the last 20 trading days; ADITYA BIRLA SUN LIFE MUTUAL FUND bought on 2 different days; sellers: mostly Promoter/PE-VC; delivery 58%. |
| 3 | **PAYTM** One 97 Communications Ltd | 72 | 21 institutions (SOCIETE GENERALE - ODI; MORGAN STANLEY ASIA SINGAPORE PTE; SOCIETE GENERALE) net bought Rs 1,758 cr (1.61% of the company) in the last 20 trading days; GOLDMAN SACHS BANK EUROPE SE bought on 2 different days; sellers: mostly FII; delivery 39%. |
| 4 | **SANSERA** Sansera Engineering Ltd | 71 | 5 institutions (KOTAK MAHINDRA MUTUAL FUND; SBI MUTUAL FUND; HDFC MUTUAL FUND) net bought Rs 2,518 cr (7.47% of the company) in the last 20 trading days; sellers: mostly Individual/HUF; delivery 47%. |
| 5 | **CORONA** CORONA Remedies Limited | 68 | 6 institutions (AXIS MUTUAL FUND; HDFC MUTUAL FUND; INVESCO MUTUAL FUND) net bought Rs 740 cr (5.46% of the company) in the last 20 trading days; sellers: mostly Other corporate; delivery 36%. |
| 6 | **MPHASIS** MphasiS Limited | 67 | 22 institutions (ICICI PRUDENTIAL MUTUAL FUND; SOCIETE GENERALE; EDELWEISS MUTUAL FUND) net bought Rs 4,731 cr (10.10% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 34%. |
| 7 | **ITCHOTELS** ITC Hotels Limited | 66 | 24 institutions (FRANKLIN TEMPLETON MUTUAL FUND; MOTILAL OSWAL MUTUAL FUND; GOVERNMENT OF SINGAPORE) net bought Rs 2,147 cr (5.69% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 24%. |
| 8 | **SCHAEFFLER** Schaeffler India Ltd | 66 | 38 institutions (SBI MUTUAL FUND; ICICI PRUDENTIAL MUTUAL FUND; MIRAE ASSET MUTUAL FUND) net bought Rs 2,834 cr (5.19% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 27%. |
| 9 | **HONASA** Honasa Consumer Limited | 66 | 17 institutions (MOTILAL OSWAL MUTUAL FUND; MIRAE ASSET MUTUAL FUND; MORGAN STANLEY ASIA SINGAPORE PTE) net bought Rs 1,535 cr (9.19% of the company) in the last 20 trading days; sellers: mostly Promoter/PE-VC; delivery 20%. |
| 10 | **PIIND** PI Industries Ltd | 61 | 2 institutions (INTEGRATED CORE STRATEGIES ASIA PTE LIMITED; SOCIETE GENERALE) net bought Rs 497 cr (2.01% of the company) in the last 20 trading days; sellers: none in block/bulk deals; delivery 56%. |

_Full top 20: `data/signals/watchlist.csv`._

## Exits being absorbed

Promoters, PE / VC funds or others selling while institutions bought, last 5 trading days:

| date | stock | sold by | sold (Rs cr) | institutions bought (Rs cr) | buyers |
|---|---|---|---:|---:|---:|
| 2026-12-16 | **SANSERA** | Individual/HUF: FATHERAJ SINGHVI (575.1 cr); UNNI KOTHENATH RAJAGOPAL (575.1 cr); D NAMITHA (165.8 cr) | 1,660 | 2,518 | 5 |
| 2026-12-17 | **HONASA** | Promoter/PE-VC: PEAK XV PARTNERS INVESTMENTS VI (1327.2 cr); SEQUOIA CAPITAL GLOBAL GROWTH FUND III-U.S./ INDIA ANNEX FUNDL.P. (308.8 cr) | 1,327 | 1,535 | 17 |
| 2026-12-18 | **LENSKART** | Promoter/PE-VC: STEADVIEW CAPITAL MAURITIUS LIMITED (817.9 cr); LTR FOCUS FUND (83.6 cr) | 818 | 902 | 12 |
| 2026-12-21 | **LENSKART** | Promoter/PE-VC: STEADVIEW CAPITAL MAURITIUS LIMITED (817.9 cr); LTR FOCUS FUND (83.6 cr) | 818 | 902 | 12 |
| 2026-12-22 | **SYRMA** | Individual/HUF: MODERN DIE CASTING LLP (304.6 cr); JASBIR SINGH GUJRAL (101.5 cr); KRISHNA KUMAR PANT (101.5 cr) | 711 | 711 | 1 |
| 2026-12-18 | **SAMBHV** | Individual/HUF: ARCHANA GOYAL (27.6 cr) | 28 | 28 | 1 |
| 2026-12-21 | **SAMBHV** | Individual/HUF: ARCHANA GOYAL (27.6 cr) | 28 | 28 | 1 |

## Data-quality warnings

- Latest day(s) 2026-12-15, 2026-12-21 come from NSE's same-day list; they are re-checked against official history over the next days.
- 2 stock(s) have no prices, so no returns.
- 275 stock(s) use NSE prices not adjusted for splits / bonuses; their returns can jump.
- 65% of the latest day's deal value was churn (prop / algo / brokers / round trips) and was left out.
- Big investors labelled by keyword guess only (add them to config/investor_map.csv): ADANI INFRA INDIA LIMITED → Group entity; ARDOUR INVESTMENT HOLDING LIMITED → Other corporate; SAMAYAT SERVICES LLP → Other corporate; GRT STRATEGIC VENTURES LLP → Other corporate; SILVERLEAF CAPITAL SERVICES PRIVATE LIMITED → Other corporate.
