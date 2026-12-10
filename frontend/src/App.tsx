import Chat from './components/Chat'

function App() {
  return (
    <div className="app">
      <header className="app-header">
        <h1>PresuBot</h1>
        <p>Consultas sobre el Presupuesto Municipal 2027</p>
      </header>
      <main className="app-main">
        <Chat />
      </main>
    </div>
  )
}

export default App