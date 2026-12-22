import { useState } from 'react'
import Chat from './components/Chat'
import { Header, type AppView } from './components/Header'
import { InfoView } from './components/InfoView'
import { ThemeProvider } from './context/ThemeContext'

function App() {
  const [view, setView] = useState<AppView>('chat')

  return (
    <ThemeProvider>
      <div className="flex h-dvh min-h-0 flex-col bg-background text-foreground">
        <Header
          view={view}
          onToggleInfo={() =>
            setView((current) => (current === 'info' ? 'chat' : 'info'))
          }
        />
        <main className="flex min-h-0 flex-1 flex-col">
          {/* Ambas vistas permanecen montadas para preservar historial, input y streaming */}
          <div
            className={
              view === 'chat'
                ? 'flex min-h-0 flex-1 flex-col'
                : 'hidden min-h-0 flex-1 flex-col'
            }
          >
            <Chat isActive={view === 'chat'} />
          </div>
          <div
            className={
              view === 'info'
                ? 'flex min-h-0 flex-1 flex-col'
                : 'hidden min-h-0 flex-1 flex-col'
            }
          >
            <InfoView onBackToChat={() => setView('chat')} />
          </div>
        </main>
      </div>
    </ThemeProvider>
  )
}

export default App
