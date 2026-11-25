export default function HomePage({ user }) {
  return (
    <section className="card">
      <h1>Welcome, {user.full_name}</h1>
      <p>You are logged in as {user.role === 'supervisor' ? 'a supervisor' : 'an attendant'}.</p>
      <p className="muted">Confined spaces will appear here in the next phase.</p>
    </section>
  )
}
