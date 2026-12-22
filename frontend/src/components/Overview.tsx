import { Bot, MessageCircle } from 'lucide-react'

export function Overview() {
  return (
    <div className="flex flex-1 animate-fade-up flex-col items-center justify-center px-4 py-16 text-center md:py-24">
      <div className="flex items-center gap-4 text-foreground">
        <Bot className="h-11 w-11" strokeWidth={1.5} />
        <span className="text-2xl font-light text-muted-foreground">+</span>
        <MessageCircle className="h-11 w-11" strokeWidth={1.5} />
      </div>
      <p className="mt-6 max-w-md text-balance text-sm leading-relaxed text-muted-foreground sm:text-base">
        Hacé una consulta sobre el{' '}
        <strong className="font-semibold text-foreground">
          Presupuesto Municipal 2027
        </strong>{' '}
        y obtendrás una respuesta basada en la información disponible.
      </p>
    </div>
  )
}
