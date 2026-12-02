# QLT-51 scale measurements

Measured on 2026-12-02 under isolated X11 (Xvfb). The baseline is
`v0.2.1` at `8e294a109fa494e5ade0fe2e446fbee68e2bc03c`. H1 preflight
ran at `de2d49b7ea35956e7252a7d930bab94132d93806`, whose application
code matches `1edd872`. The release-candidate run is still due.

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
