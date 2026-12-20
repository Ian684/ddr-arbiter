<!-- banner:start -->
<p align="center"><img src="docs/images/banner.png" alt="ddr-arbiter" width="100%"></p>
<!-- banner:end -->

# ddr-arbiter

`ddr-arbiter` is a zero-dependency discrete-cycle simulator for **multi-master DDR3 / Zynq HP-port contention** under `rr` (round-robin), `priority`, and `wrr` (weighted round-robin) arbitration — reporting achieved GB/s, p50/p95/p99 wait latency, and starvation risks.

### Quick start

```sh
git clone https://github.com/Ian684/ddr-arbiter.git
cd ddr-arbiter

python -m ddr_arbiter sim examples/pynq_z2_hp_contention.json --policy wrr
python -m ddr_arbiter sim examples/pynq_z2_hp_contention.json --policy priority --format md
```

## Development

Requires Python 3.10+; zero external dependencies.

```sh
python -m unittest discover -s tests -v
python -m compileall -q ddr_arbiter tests
```

## License

Copyright © 2026 Ian684. Licensed under the MIT License; see [LICENSE](LICENSE).
