# District referral simulation (SIMULATED)

A model comparing today's head-injury referral practice with Refer-or-Retain
on the same four demo hospitals the app uses. **It is not field data.** Every
input is an assumption written at the top of `simulate.py`, and the key ones
are varied in a sensitivity analysis.

```bash
pip install -r requirements.txt
python simulate.py        # writes results/summary.md, results/summary.json, charts/
```

![Simulated impact](charts/impact_simulated.png)

Full numbers, the sensitivity table and every assumption: [results/summary.md](results/summary.md).

## Simplifications that matter

- Today's practice is modelled kindly: doctors refer every patient who truly
  needs surgery. Refer-or-Retain is modelled with mistakes: rule misses and
  specialist errors are found only after 2 hours.
- Every mild case with a risk factor is sent to the neurosurgeon, even where
  CT is available locally. This overstates surgeon workload.
- Travel uses the app's straight-line estimate; no traffic, night or weather.
- Hub acceptance, phone-call times and the "send without calling" share are
  assumptions with no Indian measurement behind them; see the sensitivity table.
