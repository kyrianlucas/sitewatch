// A round badge with someone's initials: "Amara Okafor" -> "AO"
export function initials(name) {
  const words = name.trim().split(/\s+/).filter(Boolean)
  if (words.length === 0) return '?'
  const first = words[0][0]
  const last = words.length > 1 ? words[words.length - 1][0] : ''
  return (first + last).toUpperCase()
}

// The same name always gets the same colour, so people are easy to tell apart
const HUES = [200, 160, 260, 30, 320, 100, 230, 0]

function hueFor(name) {
  let total = 0
  for (const character of name) total = (total * 31 + character.codePointAt(0)) % 9973
  return HUES[total % HUES.length]
}

export default function Avatar({ name, size = 'medium' }) {
  return (
    <span
      className={`avatar avatar-${size}`}
      style={{ '--hue': hueFor(name) }}
      aria-hidden="true"
    >
      {initials(name)}
    </span>
  )
}
