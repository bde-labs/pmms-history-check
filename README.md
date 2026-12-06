# pmms-history-check

Check saved Freddie Mac mortgage rate history CSV files for structural and calendar errors.

![Checks](https://github.com/bde-labs/pmms-history-check/actions/workflows/checks.yml/badge.svg) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen) ![MIT](https://img.shields.io/badge/license-MIT-blue)

## Quickstart

Use your own CSV file:

```sh
uvx --from git+https://github.com/bde-labs/pmms-history-check pmms-history-check history.csv
pipx install git+https://github.com/bde-labs/pmms-history-check
pmms-history-check history.csv
```

From a source checkout, run the synthetic sample:

```sh
python3 -B -m pmms_history_check samples/clean/history.csv
```

Example output:

```text
- - shape info: field-count-runs: 9 x 4, 4 x 4, 8 x 3, 9 x 1
6 2022-11-17 columns-by-era info: methodology-break: survey now from Loan Product Advisor applications; do not splice without a flag
```

Check a saved Freddie Mac weekly mortgage-rate history CSV for row shape, publication date labels, column eras, and optional publication calendar consistency. The tool is offline: it never downloads files and does not read PDF or XLSX files. Python 3.9 or later is required; only the standard library is used. It is engineering software, not a rate outlook or advice.

The live history file changed on December 3, 2026 from mixed 9-, 4-, and 8-field quoted rows to uniform 9-field unquoted rows. Both forms are accepted. Only made-up values are included here. Download your own copy; Freddie Mac's terms say to attribute the source and not alter the document.

```sh
python3 -B -m pmms_history_check history.csv [--calendar calendar.csv] [--as-of YYYY-MM-DD] [--windows]
bash check
```

`--calendar` supplies a user-typed calendar. To make one, transcribe the publication dates and survey window start and end dates from Freddie Mac's publication calendar PDF into a CSV with the exact header `publication,begin,end` and unquoted `M/D/YYYY` dates. Put publication dates in increasing order. `--as-of` requires `--calendar` and limits missing-week checks to that date; otherwise the latest valid history date is the limit. `--windows` prints the calendar window where available, or a derived window. Windows before 2004-01-08 are unknown without a calendar row.

Exit 0 means no errors (warnings and information can still appear); exit 1 means at least one finding is an error; exit 2 means invalid input, an inaccessible file, or a command-line usage error. Input errors go to stderr and produce no stdout.

Each output line is `<where> <date> <check> <severity>: <message>`. History locations are line numbers, calendar locations are `cal:` followed by a line number, and the run summary uses `-`. Dates are ISO formatted, or `-` when invalid. The first line summarizes consecutive field-count runs.

| Code | Meaning | Severity |
|---|---|---|
| `field-count-runs` | Consecutive row field counts | info |
| `bad-field-count`, `bad-date`, `bad-number`, `rate-range` | Invalid shape, date, number, or bound | error |
| `duplicate-date`, `date-order` | Duplicate or decreasing history dates | error |
| `irregular-early-date` | Non-Friday early publication | info |
| `wednesday-unexplained`, `holiday-thursday` | Unexplained Wednesday or Thursday holiday label | warn |
| `unexpected-weekday` | Unexpected later weekday | error |
| `column-before-start`, `retired-column-value` | Value outside its column era | error |
| `early-spread-value` | Spread value before its expected start | warn |
| `methodology-break` | First row after the methodology change | info |
| `not-in-calendar`, `missing-week`, `bad-window` | Calendar mismatch or invalid window | error |
| `window-gap` | Unusual gap between calendar windows | warn |
| `uncovered-day` | Day between windows | info |
| `survey-window` | Calendar or derived window, or unknown | info |

Numbers are parsed as decimals. The per-column bounds are this tool's sanity limits, not Freddie Mac rules: rates and the margin must be greater than 0 and at most 25; points must be between 0 and 25 inclusive; spread must be between -25 and 25 inclusive. Retired columns end on November 10, 2022. From November 17, 2022 the survey uses Loan Product Advisor applications. Do not splice across that date without a flag.

The history date is the publication date, and the survey window ends the day before. In holiday weeks the window is six days, ending Tuesday, and the Wednesday publication day is in no window. A value is known only from its publication date at noon ET. Never use it for earlier dates or fill it backward over its window.

The listed holidays are January 1, July 4, December 25, Thanksgiving, Veterans Day from 2021, and Juneteenth from 2025. Freddie Mac had not posted a 2027 publication calendar when this was written.

Sources:

- https://www.freddiemac.com/pmms
- https://www.freddiemac.com/pmms/docs/PMMS_history.csv
- https://www.freddiemac.com/pmms/docs/PMMS_Publication_Calendar.pdf
- https://fred.stlouisfed.org/series/MORTGAGE30US

## Contributing

Report problems and suggest changes in [issues](https://github.com/bde-labs/pmms-history-check/issues). Discuss ideas in [Discussions](https://github.com/bde-labs/pmms-history-check/discussions).
