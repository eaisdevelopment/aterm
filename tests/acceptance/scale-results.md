# QLT-51 scale measurements

Measured on 2026-12-02 under isolated X11 (Xvfb). The baseline is
`v0.2.1` at `8e294a109fa494e5ade0fe2e446fbee68e2bc03c`. H1 preflight
ran at `de2d49b7ea35956e7252a7d930bab94132d93806`, whose application
code matches `1edd872`.

[The scale runner](measure_scale.py) starts four projects with the same number
of private tmux sessions per project. Startup runs from importing the GUI
through seeing fixture text in the first focused VTE. Switch timing covers 12
successive project selections ending in a focused VTE. CPU is measured over
two seconds and reported as a percentage of one core. Each streaming session
prints twice per second. All sessions were attached in every sample.

| Revision | Attached | Output | Startup ms | Median switch ms | Max switch ms | GUI / tmux RSS MiB | GUI / tmux CPU % |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 0.2.1 | 12 | idle | 757.4 | 2.9 | 82.1 | 122.8 / 6.0 | 1.0 / 1.0 |
| 0.2.1 | 12 | streaming | 623.9 | 1.9 | 71.7 | 122.3 / 6.1 | 2.0 / 1.5 |
| 0.2.1 | 24 | idle | 778.4 | 1.7 | 46.4 | 123.3 / 7.7 | 1.0 / 0.0 |
| 0.2.1 | 24 | streaming | 656.0 | 2.6 | 69.8 | 123.9 / 7.7 | 2.5 / 4.0 |
| 0.2.1 | 48 | idle | 783.0 | 1.0 | 59.2 | 126.5 / 11.0 | 1.5 / 1.0 |
| 0.2.1 | 48 | streaming | 1137.3 | 1.2 | 55.5 | 127.2 / 11.0 | 5.5 / 11.5 |
| H1 preflight | 12 | idle | 792.7 | 1.9 | 64.2 | 124.4 / 6.1 | 1.0 / 0.5 |
| H1 preflight | 12 | streaming | 693.3 | 3.7 | 78.0 | 124.4 / 6.2 | 2.0 / 1.5 |
| H1 preflight | 24 | idle | 695.5 | 0.5 | 45.6 | 126.2 / 7.9 | 1.0 / 0.5 |
| H1 preflight | 24 | streaming | 715.3 | 0.7 | 44.0 | 126.4 / 7.8 | 2.5 / 3.0 |
| H1 preflight | 48 | idle | 794.7 | 1.5 | 56.7 | 129.5 / 11.1 | 1.5 / 0.5 |
| H1 preflight | 48 | streaming | 709.7 | 1.2 | 55.6 | 129.9 / 11.2 | 5.5 / 10.5 |

## 0.3.0 candidate measurements

Measured on 2026-12-02 under isolated X11 using v0.2.1 at `8e294a1`
and the 0.3.0 candidate at `4755e73`. Both series used the same runner
in the same test window. All sessions were attached. Each row is a
single-run observation.

| Revision | Attached | Output | Startup ms | Median switch ms | Max switch ms | GUI / tmux RSS MiB | GUI / tmux CPU % |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 0.2.1 | 12 | idle | 2138.1 | 5.0 | 65.0 | 122.4 / 6.1 | 1.0 / 0.5 |
| 0.3.0 | 12 | idle | 2064.2 | 4.2 | 91.9 | 125.0 / 6.1 | 1.0 / 0.0 |
| 0.2.1 | 12 | streaming | 2302.2 | 2.4 | 139.2 | 122.6 / 6.2 | 2.0 / 1.5 |
| 0.3.0 | 12 | streaming | 2800.7 | 4.1 | 91.2 | 125.3 / 6.2 | 1.5 / 1.0 |
| 0.2.1 | 24 | idle | 2190.3 | 7.7 | 95.3 | 123.8 / 7.8 | 1.5 / 0.0 |
| 0.3.0 | 24 | idle | 2040.4 | 6.8 | 95.1 | 126.4 / 7.9 | 1.0 / 0.0 |
| 0.2.1 | 24 | streaming | 2483.1 | 4.0 | 152.1 | 124.4 / 7.8 | 2.5 / 3.0 |
| 0.3.0 | 24 | streaming | 2673.7 | 7.3 | 85.3 | 127.1 / 7.8 | 3.0 / 3.0 |
| 0.2.1 | 48 | idle | 3070.0 | 3.9 | 186.6 | 126.6 / 10.9 | 1.5 / 1.0 |
| 0.3.0 | 48 | idle | 2756.9 | 6.0 | 90.0 | 129.6 / 11.1 | 2.5 / 3.0 |
| 0.2.1 | 48 | streaming | 3538.7 | 11.5 | 174.8 | 128.4 / 11.2 | 5.0 / 8.0 |
| 0.3.0 | 48 | streaming | 3262.9 | 6.2 | 128.9 | 131.2 / 11.3 | 5.5 / 9.0 |

In the 48-session streaming run, startup measured 3.26 s, median project
switching 6.2 ms, and GUI memory 131.2 MiB. The baseline measured
3.54 s, 11.5 ms and 128.4 MiB in the same workload. Startup and
switching varied across the other cases. GUI memory was consistently
higher by about 2.5 to 3 MiB in these samples.

Run one case on each revision under the private environment described in the
[acceptance instructions](README.md). Set `PYTHONPATH` to the checkout being
measured and run the same script for both revisions.

```sh
PYTHONPATH="$PWD" /usr/bin/python3 tests/acceptance/measure_scale.py 48 streaming
```

Repeat for 12, 24 and 48 terminals in `idle` and `streaming` modes.
Keep display and input conditions the same. These single-run observations are
the starting point for trends. The [large-file runner](viewer_measure.py)
and the [snapshot undo runner](viewer_edit_measure.py) measure the separate
GTK workloads. [PRF-01](prf01-results.md) records the earlier undo comparison.

## PRF-05 attachment timing experiment

On 2026-12-02 the local 0.4.0 integration trial
`cbe1110a4267e8df9465bebd6afe92278f6bd5de` ran 24 paired samples in private
Xvfb or native Weston sessions. Each pair used the same configuration,
number of live tmux panes and output cadence. The first project was selected
as soon as the window built. The comparison used the current eager path
and a probe that postponed VTE attachment for unwatched terminals in hidden
projects until the first visit. The mixed workload kept 18 watched hidden
terminals attached from startup and confirmed that streaming text updates
arrived while those projects were hidden.

Startup runs from importing the application to the first mapped, focused
terminal showing its own fixture text. First visit runs from the request to
open a previously unseen project to the same readiness check, including any
postponed attachments. The table gives the median change across three
pairs with the range in parentheses. Negative values mean the probe was
faster. Client counts come from the private tmux server.

| Display | Terminals | Output | Watched hidden | Startup change, ms | First visit change, ms | Initial clients, eager → deferred |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| X11 | 24 | Idle | 0 | +302 (+2 to +623) | +157 (+141 to +198) | 24 → 6 |
| X11 | 24 | Streaming | 0 | −576 (−579 to −480) | +240 (+106 to +261) | 24 → 6 |
| X11 | 48 | Idle | 0 | −78 (−242 to +717) | +442 (+283 to +480) | 48 → 12 |
| X11 | 48 | Streaming | 0 | +306 (−90 to +472) | +346 (+307 to +385) | 48 → 12 |
| X11 | 48 | Idle | 18 | −300 (−450 to +203) | +174 (+114 to +218) | 48 → 30 |
| X11 | 48 | Streaming | 18 | −285 (−841 to +116) | +221 (+193 to +286) | 48 → 30 |
| Wayland | 24 | Streaming | 0 | +172 (−76 to +796) | +199 (+186 to +328) | 24 → 6 |
| Wayland | 48 | Streaming | 18 | −9 (−78 to +23) | +162 (+69 to +233) | 48 → 30 |

All 48 runs recovered the same session names, window IDs, pane IDs and pane
PIDs by the time all four projects had been visited. The 16-CPU host's
one-minute load average ranged from 62 to 82 during the probes. Pair order
alternated to reduce ordering effects. A production implementation would
require its own launch and session-survival measurements.

The 24-terminal X11 streaming workload gained about half a second at startup.
The corresponding native Wayland workload showed no repeatable gain. With
48 streaming terminals and 18 watched hidden terminals, native Wayland
showed a 9 ms median startup gain and a 162 ms median first-visit cost.
Keeping the eager path for 0.4.0 is recommended, pending the owner's
disposition. A fresh trial should measure startup and first visits together
with the owner's normal Watch coverage.

## 0.3.0 recheck after the history clock fix

On 2026-12-03, the same isolated X11 runner alternated between v0.2.1 at
`8e294a1` and the 0.3.0 recheck at `c44c35f`. Each row shows one run of
each revision in that order. Every configured session attached. These
measurements were taken during the release recheck on the shared host
and are observations under D-09(c).

| Attached | Output | Startup ms | Median switch ms | Max switch ms | GUI RSS MiB | tmux RSS MiB | GUI CPU % | tmux CPU % |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 12 | Idle | 1367.3 → 4755.5 | 4.6 → 4.3 | 54.9 → 128.1 | 124.1 → 126.4 | 6.1 → 6.2 | 0.5 → 1.5 | 0.0 → 0.0 |
| 12 | Streaming | 2222.7 → 4255.0 | 4.1 → 6.0 | 75.8 → 99.3 | 124.3 → 126.7 | 6.1 → 6.2 | 1.0 → 1.5 | 1.0 → 1.0 |
| 24 | Idle | 2853.3 → 3486.8 | 5.9 → 6.0 | 114.8 → 128.3 | 125.4 → 127.7 | 7.7 → 7.8 | 1.0 → 1.0 | 0.5 → 0.0 |
| 24 | Streaming | 4434.0 → 4333.0 | 15.0 → 3.6 | 153.5 → 136.2 | 126.2 → 128.8 | 7.8 → 7.9 | 3.0 → 2.5 | 2.5 → 3.0 |
| 48 | Idle | 3086.5 → 4842.6 | 13.5 → 10.9 | 253.6 → 190.3 | 128.2 → 130.8 | 10.9 → 11.0 | 1.0 → 1.0 | 0.5 → 1.0 |
| 48 | Streaming | 5081.0 → 5332.9 | 4.6 → 3.1 | 311.6 → 265.7 | 130.8 → 133.2 | 11.3 → 11.5 | 4.5 → 5.0 | 7.5 → 7.0 |

Startup took longer on the candidate in these pairs. The 48-session
streaming run moved from 5.08 s to 5.33 s. Its median project switch moved
from 4.6 ms to 3.1 ms, and GUI memory rose by about 2.5 MiB. The startup
difference varied substantially with the workload.

## Exact 0.3.0 release candidate

On 2026-12-03, the [scale runner](measure_scale.py) compared v0.2.1
(`8e294a1`) with the 0.3.0 candidate (`3ba5662`) in private Xvfb
and native GTK Wayland sessions under nested Sway. Each row shows
one pair, with the baseline first in the table. Run order was baseline first
for idle and candidate first for streaming. Both revisions attached
all configured terminals in every sample.

The 16-CPU shared host recorded one-minute load averages of
120 to 134 at the start of the pairs. These single
observations report trends for D-09(c).

| Display | Attached | Output | Startup ms | Median switch ms | Max switch ms | GUI RSS MiB | tmux RSS MiB | GUI CPU % | tmux CPU % |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| X11 | 12 | Idle | 3280.6 → 2338.1 | 12.1 → 6.1 | 152.7 → 159.9 | 124.1 → 125.8 | 6.1 → 6.2 | 0.5 → 0.5 | 0.5 → 0.5 |
| X11 | 12 | Streaming | 4131.3 → 3137.4 | 5.4 → 8.4 | 140.2 → 134.9 | 123.8 → 126.1 | 6.1 → 6.2 | 1.5 → 2.0 | 1.0 → 1.0 |
| X11 | 24 | Idle | 3747.9 → 5096.3 | 6.6 → 6.0 | 251.9 → 97.5 | 125.2 → 127.4 | 7.7 → 7.8 | 1.0 → 1.0 | 0.0 → 0.0 |
| X11 | 24 | Streaming | 3594.2 → 5805.7 | 11.3 → 1.7 | 228.8 → 109.5 | 121.5 → 127.9 | 7.7 → 8.0 | 2.0 → 2.5 | 3.0 → 3.0 |
| X11 | 48 | Idle | 5915.0 → 7052.2 | 26.3 → 6.9 | 365.8 → 166.8 | 127.3 → 130.4 | 11.0 → 11.1 | 1.0 → 1.5 | 1.0 → 2.5 |
| X11 | 48 | Streaming | 4424.5 → 5333.2 | 6.5 → 13.1 | 237.9 → 309.8 | 128.8 → 132.8 | 11.2 → 11.4 | 4.5 → 4.5 | 6.5 → 7.0 |
| Wayland | 12 | Idle | 4132.0 → 3055.0 | 8.8 → 8.6 | 175.5 → 134.9 | 74.3 → 77.2 | 6.1 → 6.2 | 2.5 → 2.5 | 0.5 → 0.0 |
| Wayland | 12 | Streaming | 2478.7 → 2671.7 | 11.0 → 6.6 | 204.5 → 145.0 | 75.1 → 78.1 | 6.1 → 6.2 | 3.0 → 3.5 | 1.5 → 0.5 |
| Wayland | 24 | Idle | 1887.4 → 2728.1 | 2.0 → 4.4 | 123.8 → 153.3 | 76.5 → 79.0 | 7.7 → 7.8 | 3.0 → 3.0 | 0.5 → 0.5 |
| Wayland | 24 | Streaming | 3778.1 → 2958.4 | 15.6 → 9.4 | 168.3 → 219.8 | 77.1 → 79.8 | 7.8 → 7.9 | 4.0 → 3.5 | 2.5 → 2.5 |
| Wayland | 48 | Idle | 4166.6 → 4599.9 | 4.2 → 4.1 | 298.6 → 231.5 | 79.0 → 82.3 | 11.0 → 11.1 | 2.5 → 4.0 | 1.0 → 1.0 |
| Wayland | 48 | Streaming | 4314.6 → 4705.7 | 3.1 → 7.9 | 255.5 → 237.6 | 80.3 → 84.1 | 11.2 → 11.4 | 5.0 → 5.5 | 6.0 → 8.0 |

Startup was faster in 4 of the 12 pairs.
GUI memory changed by a median of +2.9 MiB across the pairs.

## Merged 0.3.0 release candidate

On 2026-12-03, the [scale runner](measure_scale.py) compared v0.2.1
(`8e294a1`) with the 0.3.0 candidate (`6c28a64`) in private Xvfb
and native GTK Wayland sessions under nested Sway. Each row shows
one pair, with the baseline first in the table. Run order was baseline first
for idle and candidate first for streaming. Both revisions attached
all configured terminals in every sample.

The 16-CPU shared host recorded one-minute load averages of
46 to 51 at the start of the pairs. These single
observations report trends for D-09(c).

| Display | Attached | Output | Startup ms | Median switch ms | Max switch ms | GUI RSS MiB | tmux RSS MiB | GUI CPU % | tmux CPU % |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| X11 | 12 | Idle | 1325.6 → 1685.9 | 10.1 → 5.7 | 81.1 → 106.6 | 124.4 → 127.2 | 6.0 → 6.2 | 1.5 → 1.0 | 0.0 → 0.0 |
| X11 | 12 | Streaming | 1030.4 → 1342.4 | 2.0 → 4.6 | 58.1 → 116.8 | 125.0 → 127.4 | 6.0 → 6.2 | 2.0 → 2.5 | 1.5 → 1.5 |
| X11 | 24 | Idle | 1466.8 → 1295.9 | 3.4 → 6.1 | 88.4 → 70.6 | 126.3 → 128.8 | 7.8 → 7.7 | 1.0 → 1.0 | 0.5 → 0.5 |
| X11 | 24 | Streaming | 1310.5 → 1366.6 | 5.6 → 4.2 | 104.9 → 82.9 | 127.1 → 129.3 | 7.8 → 7.8 | 3.5 → 3.0 | 5.0 → 5.0 |
| X11 | 48 | Idle | 2231.9 → 2439.9 | 3.9 → 4.4 | 87.0 → 134.7 | 129.2 → 132.2 | 11.0 → 11.1 | 2.5 → 2.0 | 1.0 → 2.0 |
| X11 | 48 | Streaming | 1622.3 → 2445.7 | 8.2 → 1.9 | 182.4 → 97.4 | 130.2 → 133.6 | 11.1 → 11.2 | 7.5 → 8.0 | 14.0 → 15.0 |
| Wayland | 12 | Idle | 1357.6 → 718.0 | 10.7 → 5.0 | 80.6 → 131.6 | 76.0 → 78.9 | 6.1 → 6.1 | 4.5 → 4.0 | 0.0 → 0.0 |
| Wayland | 12 | Streaming | 1609.0 → 1191.2 | 7.0 → 8.1 | 136.3 → 120.9 | 76.5 → 79.1 | 6.1 → 6.2 | 5.5 → 6.0 | 1.5 → 2.0 |
| Wayland | 24 | Idle | 1252.8 → 1719.7 | 4.4 → 4.1 | 98.0 → 64.7 | 77.9 → 80.9 | 7.8 → 7.8 | 3.5 → 3.5 | 0.0 → 0.5 |
| Wayland | 24 | Streaming | 1403.1 → 1660.1 | 6.8 → 2.6 | 63.3 → 319.5 | 78.1 → 81.1 | 7.8 → 7.9 | 6.5 → 5.5 | 4.5 → 5.5 |
| Wayland | 48 | Idle | 1795.1 → 1970.5 | 4.1 → 2.7 | 127.6 → 84.7 | 81.2 → 84.0 | 11.0 → 11.1 | 4.5 → 5.0 | 1.0 → 2.5 |
| Wayland | 48 | Streaming | 1891.5 → 1813.8 | 1.8 → 2.9 | 132.5 → 174.7 | 81.6 → 85.2 | 11.1 → 11.3 | 9.5 → 9.5 | 12.5 → 13.0 |

Startup was faster in 4 of the 12 pairs.
GUI memory changed by a median of +2.9 MiB across the pairs.
