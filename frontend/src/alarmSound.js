// The alarm sound: a two-tone beep every second, made by the browser itself.
import { useCallback, useEffect, useRef, useState } from 'react'

function beep(context) {
  // High then low, like a gas monitor
  ;[
    [880, 0],
    [660, 0.25],
  ].forEach(([pitch, delay]) => {
    const start = context.currentTime + delay
    const tone = context.createOscillator()
    const volume = context.createGain()
    tone.type = 'square'
    tone.frequency.value = pitch
    volume.gain.setValueAtTime(0.15, start)
    volume.gain.setValueAtTime(0, start + 0.2)
    tone.connect(volume).connect(context.destination)
    tone.start(start)
    tone.stop(start + 0.2)
  })
}

// Sounds while `on` is true. Browsers only allow sound after the person has
// clicked something on the page, so `blocked` says when we need that click.
export function useAlarmSound(on) {
  const contextRef = useRef(null)
  const [blocked, setBlocked] = useState(false)

  useEffect(() => {
    if (!on) return undefined
    contextRef.current ??= new AudioContext()
    const context = contextRef.current

    function tick() {
      if (context.state === 'running') {
        setBlocked(false)
        beep(context)
      } else {
        // Try again; this works once the person has clicked somewhere
        context.resume().catch(() => {})
        setBlocked(true)
      }
    }
    tick()
    const timer = setInterval(tick, 1000)
    return () => clearInterval(timer)
  }, [on])

  const allowSound = useCallback(() => {
    contextRef.current?.resume().then(() => setBlocked(false))
  }, [])

  return { blocked: on && blocked, allowSound }
}
