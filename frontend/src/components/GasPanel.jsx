// The live gas levels in one space, next to the alarm limits set on its permit

// A monitor sends every 2 seconds, so 10 seconds of silence means something is wrong
const NO_SIGNAL_AFTER_SECONDS = 10

// The O2 bar runs from 16% to 26%, wide enough to show both alarm limits
const O2_SCALE = { low: 16, high: 26 }

// Where a value sits along the O2 bar, from 0 to 100
function o2Position(level) {
  const share = (level - O2_SCALE.low) / (O2_SCALE.high - O2_SCALE.low)
  return Math.min(100, Math.max(0, share * 100))
}

// The alarm rules are the same as the backend's (app/alarms.py), so a tile turns red as
// soon as the level is dangerous, even on a closed permit where no alarm sounds.
// "Rising" is only a colour on screen, halfway to the alarm: it never starts an alarm.
const GASES = [
  {
    key: 'h2s',
    name: 'H2S',
    label: 'Hydrogen sulphide',
    unit: 'ppm',
    alarm: (space) => `alarm ≥ ${space.h2s_max}`,
    dangerous: (level, space) => level >= space.h2s_max,
    rising: (level, space) => level >= space.h2s_max / 2,
    fill: (level, space) => (level / space.h2s_max) * 100,
  },
  {
    key: 'o2',
    name: 'O2',
    label: 'Oxygen',
    unit: '%',
    alarm: (space) => `alarm < ${space.o2_min} or > ${space.o2_max}`,
    dangerous: (level, space) => level < space.o2_min || level > space.o2_max,
    rising: (level, space) => level < space.o2_min + 0.5 || level > space.o2_max - 0.5,
    band: true,
  },
  {
    key: 'lel',
    name: 'LEL',
    label: 'Flammable gas',
    unit: '%',
    alarm: (space) => `alarm ≥ ${space.lel_max}`,
    dangerous: (level, space) => level >= space.lel_max,
    rising: (level, space) => level >= space.lel_max / 2,
    fill: (level, space) => (level / space.lel_max) * 100,
  },
  {
    key: 'co',
    name: 'CO',
    label: 'Carbon monoxide',
    unit: 'ppm',
    alarm: (space) => `alarm ≥ ${space.co_max}`,
    dangerous: (level, space) => level >= space.co_max,
    rising: (level, space) => level >= space.co_max / 2,
    fill: (level, space) => (level / space.co_max) * 100,
  },
]

function levelState(gas, level, space) {
  if (level == null) return 'none'
  if (gas.dangerous(level, space)) return 'danger'
  if (gas.rising(level, space)) return 'rising'
  return 'ok'
}

// A small bar under the number. Decoration only: the number says the same thing.
function Meter({ gas, level, space }) {
  if (gas.band) {
    const from = o2Position(space.o2_min)
    const to = o2Position(space.o2_max)
    return (
      <div className="meter meter-band" aria-hidden="true">
        <span className="meter-safe" style={{ left: `${from}%`, width: `${to - from}%` }} />
        {level != null && <span className="meter-needle" style={{ left: `${o2Position(level)}%` }} />}
      </div>
    )
  }
  const fill = level == null ? 0 : Math.min(100, Math.max(0, gas.fill(level, space)))
  return (
    <div className="meter" aria-hidden="true">
      <span className="meter-fill" style={{ width: `${fill}%` }} />
      <span className="meter-half" />
    </div>
  )
}

export default function GasPanel({ space, reading, now }) {
  const secondsAgo = reading
    ? Math.max(0, Math.round((now - Date.parse(reading.recorded_at)) / 1000))
    : null
  const noSignal = reading == null || secondsAgo >= NO_SIGNAL_AFTER_SECONDS

  let status = `Live · updated ${secondsAgo}s ago`
  if (reading == null) status = 'No readings yet'
  else if (noSignal) status = `No signal for ${secondsAgo}s`

  return (
    <section className="gas-panel" aria-label={`Gas levels in ${space.name}`}>
      <div className={`gas-grid ${noSignal ? 'no-signal' : ''}`}>
        {GASES.map((gas) => {
          const level = reading ? reading[gas.key] : null
          let state = levelState(gas, level, space)
          // An old reading keeps its red, but nothing else: green would look like "safe"
          if (noSignal && state !== 'danger') state = 'none'
          return (
            <div key={gas.key} className={`gas gas-${state}`} title={gas.label}>
              <div className="gas-top">
                <span className="gas-name">{gas.name}</span>
                <span className="gas-limit">{gas.alarm(space)}</span>
              </div>
              <span className="gas-value">
                {level != null ? level.toFixed(1) : '--'}
                <small>{gas.unit}</small>
              </span>
              {state === 'danger' && <span className="visually-hidden">Over the alarm limit</span>}
              {state === 'rising' && <span className="visually-hidden">Getting close to the limit</span>}
              <Meter gas={gas} level={noSignal ? null : level} space={space} />
            </div>
          )
        })}
      </div>
      <p className={`gas-status ${noSignal ? 'signal-warning' : ''}`}>
        <span className="status-dot" aria-hidden="true" />
        {status}
      </p>
    </section>
  )
}
