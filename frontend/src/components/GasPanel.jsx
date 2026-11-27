// The live gas levels in one space, next to the alarm limits set on its permit

// A monitor sends every 2 seconds, so 10 seconds of silence means something is wrong
const NO_SIGNAL_AFTER_SECONDS = 10

const GASES = [
  { key: 'h2s', name: 'H2S', unit: 'ppm', alarm: (space) => `alarm ≥ ${space.h2s_max}` },
  {
    key: 'o2',
    name: 'O2',
    unit: '%',
    alarm: (space) => `alarm < ${space.o2_min} or > ${space.o2_max}`,
  },
  { key: 'lel', name: 'LEL', unit: '%', alarm: (space) => `alarm ≥ ${space.lel_max}` },
  { key: 'co', name: 'CO', unit: 'ppm', alarm: (space) => `alarm ≥ ${space.co_max}` },
]

export default function GasPanel({ space, reading, now }) {
  const secondsAgo = reading
    ? Math.max(0, Math.round((now - Date.parse(reading.recorded_at)) / 1000))
    : null
  const noSignal = reading == null || secondsAgo >= NO_SIGNAL_AFTER_SECONDS

  let status = `Updated ${secondsAgo}s ago`
  if (reading == null) status = 'No readings yet'
  else if (noSignal) status = `No signal for ${secondsAgo}s`

  return (
    <section className="gas-panel" aria-label={`Gas levels in ${space.name}`}>
      <div className={`gas-grid ${noSignal ? 'no-signal' : ''}`}>
        {GASES.map((gas) => (
          <div key={gas.key} className="gas">
            <span className="gas-name">{gas.name}</span>
            <span className="gas-value">
              {reading ? reading[gas.key].toFixed(1) : '--'} <small>{gas.unit}</small>
            </span>
            <span className="muted small">{gas.alarm(space)}</span>
          </div>
        ))}
      </div>
      <p className={`small ${noSignal ? 'signal-warning' : 'muted'}`}>{status}</p>
    </section>
  )
}
