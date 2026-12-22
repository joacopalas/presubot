import type { ReactNode } from 'react'
import {
  AlertTriangle,
  ArrowLeft,
  Bot,
  CheckCircle2,
  Info,
  Sparkles,
} from 'lucide-react'
import { Button } from './ui/Button'

/**
 * Contenido editable de la pestaña Información.
 * Modificá estos textos para actualizar la vista sin tocar el layout.
 */
export const INFO_CONTENT = {
  intro:
    'PresuBot es un asistente con inteligencia artificial que responde consultas sobre el Presupuesto Municipal 2027 a partir de la información presupuestaria disponible.',
  capabilities: [
    'Consultar montos, partidas y denominaciones del Presupuesto 2027.',
    'Buscar información por entidad, programa, fuente de financiamiento o jurisdicción.',
    'Explicar y resumir los resultados encontrados, citando las referencias disponibles.',
    'Mantener el contexto de la conversación durante la sesión actual.',
  ],
  limitations: [
    'Las respuestas se basan únicamente en los datos cargados del Presupuesto 2027; pueden estar incompletas o no reflejar cambios posteriores.',
    'Puede cometer errores de interpretación. Verificá los montos y datos sensibles antes de tomar decisiones.',
    'No procesa archivos adjuntos, imágenes ni audio.',
    'No reemplaza el asesoramiento oficial de las áreas de Presupuesto o Hacienda.',
  ],
  version: 'v0.1.0',
  contact:
    'Para consultas sobre el contenido o para reportar respuestas incorrectas, comunicate con el equipo responsable del Presupuesto Municipal 2027.',
} as const

function InfoCard({
  icon,
  title,
  children,
}: {
  icon: ReactNode
  title: string
  children: ReactNode
}) {
  return (
    <section className="rounded-xl border border-border bg-card p-5 text-card-foreground shadow-sm">
      <div className="mb-3 flex items-center gap-2.5">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-muted text-muted-foreground">
          {icon}
        </span>
        <h3 className="text-base font-semibold tracking-tight">{title}</h3>
      </div>
      <div className="text-sm leading-relaxed text-muted-foreground">
        {children}
      </div>
    </section>
  )
}

export function InfoView({ onBackToChat }: { onBackToChat: () => void }) {
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-3xl px-4 py-6 sm:py-10">
        <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight text-foreground">
              Información
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Acerca de PresuBot y cómo puede ayudarte.
            </p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={onBackToChat}
            className="w-fit rounded-lg"
          >
            <ArrowLeft className="h-4 w-4" />
            Volver al chat
          </Button>
        </div>

        <div className="grid gap-4">
          <InfoCard
            icon={<Bot className="h-4 w-4" />}
            title="Descripción del asistente"
          >
            <p>{INFO_CONTENT.intro}</p>
          </InfoCard>

          <InfoCard
            icon={<Sparkles className="h-4 w-4" />}
            title="Qué puede hacer"
          >
            <ul className="space-y-2">
              {INFO_CONTENT.capabilities.map((item) => (
                <li key={item} className="flex gap-2.5">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-foreground/70" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </InfoCard>

          <InfoCard
            icon={<AlertTriangle className="h-4 w-4" />}
            title="Limitaciones"
          >
            <ul className="space-y-2">
              {INFO_CONTENT.limitations.map((item) => (
                <li key={item} className="flex gap-2.5">
                  <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-muted-foreground/70" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </InfoCard>

          <InfoCard
            icon={<Info className="h-4 w-4" />}
            title="Versión y contacto"
          >
            <div className="space-y-2">
              <p>
                <span className="font-medium text-foreground">Versión:</span>{' '}
                {INFO_CONTENT.version}
              </p>
              <p>{INFO_CONTENT.contact}</p>
            </div>
          </InfoCard>
        </div>
      </div>
    </div>
  )
}
