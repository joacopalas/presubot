import { Info } from 'lucide-react'
import { cn } from '../lib/utils'
import { ThemeToggle } from './ThemeToggle'

export type AppView = 'chat' | 'info'

interface HeaderProps {
  view: AppView
  onToggleInfo: () => void
}

export function Header({ view, onToggleInfo }: HeaderProps) {
  const isInfoOpen = view === 'info'
  const toggleLabel = isInfoOpen ? 'Volver al chat' : 'Abrir información'

  return (
    <header className="shrink-0 border-b border-border/70 bg-background">
      <div className="mx-auto flex w-full max-w-3xl items-center justify-between gap-4 px-4 py-3">
        <div className="min-w-0">
          <h1 className="truncate text-base font-semibold tracking-tight text-foreground">
            PresuBot
          </h1>
          <p className="truncate text-xs text-muted-foreground sm:text-sm">
            Consultas sobre el Presupuesto Municipal 2027
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          <ThemeToggle />
          <button
            type="button"
            onClick={onToggleInfo}
            aria-label={toggleLabel}
            aria-pressed={isInfoOpen}
            title={toggleLabel}
            className={cn(
              'inline-flex h-9 w-9 items-center justify-center rounded-lg border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background',
              isInfoOpen
                ? 'border-primary bg-primary text-primary-foreground'
                : 'border-input bg-background text-muted-foreground hover:bg-accent hover:text-foreground',
            )}
          >
            <Info className="h-[1.15rem] w-[1.15rem]" />
          </button>
        </div>
      </div>
    </header>
  )
}
