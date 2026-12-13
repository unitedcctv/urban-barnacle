import type { StoolColourPublic } from "../../client"

export const stoolRegions = [
  { id: "top", label: "Top" },
  { id: "body", label: "Body" },
  { id: "pattern", label: "Pattern" },
] as const

export type StoolRegion = (typeof stoolRegions)[number]["id"]
export type StoolSelection = Record<StoolRegion, string>

export interface StoolDesign {
  name: string
  assets: string
  width: number
  height: number
}

export const splashStool: StoolDesign = {
  name: "Splash stool",
  assets: "/assets/stools/splash",
  width: 380,
  height: 684,
}

// Keep the existing product opt-in until the per-item editor is integrated.
export function stoolDesignForItem(itemId: string): StoolDesign | undefined {
  const configuredId = import.meta.env.VITE_SPLASH_STOOL_ITEM_ID?.trim()
  return configuredId && configuredId === itemId ? splashStool : undefined
}

export function stoolEnquiryMessage(
  item: { id: string; title: string },
  colours: Record<StoolRegion, StoolColourPublic>,
): string {
  return [
    `I'd like to enquire about a custom colour combination for ${item.title}.`,
    `Product reference: ${item.id}`,
    "",
    ...stoolRegions.map(({ id, label }) => {
      const colour = colours[id]
      return `${label}: ${colour.colour} - ${colour.manufacturer}, ${colour.material} (${colour.colour_hex}); filament reference: ${colour.id}`
    }),
    "",
    "Please let me know about availability, pricing and lead time.",
  ].join("\n")
}
