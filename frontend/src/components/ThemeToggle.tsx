import { Moon, Sun } from 'lucide-react'
import { Button } from './ui/Button'
import { useTheme } from '../context/ThemeContext'

export function ThemeToggle() {
  const { isDarkMode, toggleTheme } = useTheme()

  return (
    <Button
      variant="outline"
      size="icon"
      onClick={toggleTheme}
      aria-label={isDarkMode ? 'Cambiar a tema claro' : 'Cambiar a tema oscuro'}
      title={isDarkMode ? 'Cambiar a tema claro' : 'Cambiar a tema oscuro'}
      className="h-9 w-9 rounded-lg bg-background text-muted-foreground hover:text-foreground"
    >
      {isDarkMode ? (
        <Moon className="h-[1.15rem] w-[1.15rem]" />
      ) : (
        <Sun className="h-[1.15rem] w-[1.15rem]" />
      )}
    </Button>
  )
}
