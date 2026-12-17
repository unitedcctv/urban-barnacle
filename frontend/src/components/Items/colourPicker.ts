import type {
  ColourOption,
  ColourPickerPublic,
  Draft,
  RecipeOutput,
  StoolColourPublic,
} from "../../client"

export type ColourSelection = Record<string, ColourOption>
const prefix = "ubdm-colour-enquiry:"
const lifetime = 24 * 60 * 60 * 1000

export function enquiryMessage(
  item: { id: string; title: string },
  config: ColourPickerPublic,
  selection: ColourSelection,
) {
  const message = [
    `I'd like to enquire about a custom colour combination for ${item.title.slice(
      0,
      255,
    )}.`,
    `Product reference: ${item.id}; design version: ${config.version}`,
    "",
    ...config.regions.map(({ id, label }) => {
      const colour = selection[id]
      return `${label}: ${colour.colour} — ${colour.manufacturer}, ${colour.material} (${colour.colour_hex}); filament reference: ${colour.id}`
    }),
    "",
    "Please let me know about availability, pricing and lead time.",
  ].join("\n")
  if (message.length > 5000) throw new Error("The colour summary is too long.")
  return message
}

export function storeEnquiry(message: string): string {
  if (message.length > 5000) throw new Error("The colour summary is too long.")
  try {
    const keys = Object.keys(sessionStorage).filter((key) =>
      key.startsWith(prefix),
    )
    // Bound retained drafts without discarding the new handoff on reload.
    for (const key of keys.slice(0, Math.max(0, keys.length - 9))) {
      sessionStorage.removeItem(key)
    }
    const id = crypto.randomUUID()
    sessionStorage.setItem(
      prefix + id,
      JSON.stringify({ message, expires: Date.now() + lifetime }),
    )
    return id
  } catch {
    throw new Error(
      "Your browser couldn't save the selected colours. Enable session storage and try again.",
    )
  }
}

export function readEnquiry(id: string): { message?: string; error?: string } {
  try {
    if (!/^[0-9a-f-]{36}$/i.test(id)) throw new Error()
    const data = JSON.parse(sessionStorage.getItem(prefix + id) ?? "null")
    if (
      !data ||
      typeof data.message !== "string" ||
      data.message.length > 5000 ||
      typeof data.expires !== "number" ||
      data.expires < Date.now()
    )
      throw new Error()
    return { message: data.message }
  } catch {
    return {
      error:
        "Your selected colour details are unavailable or have expired. Return to the item and choose your colours again before sending your enquiry.",
    }
  }
}

export function draftPreview(
  draft: Draft,
  recipe: RecipeOutput,
  palette: StoolColourPublic[],
): ColourPickerPublic | undefined {
  const generated = draft.generated
  if (
    !generated ||
    recipe.regions.some((region) => !generated.masks[region.id])
  )
    return
  return {
    version: 0,
    width: draft.source.width,
    height: draft.source.height,
    original_url: draft.source.asset.url,
    fixed_url: generated.fixed.url,
    shadows_url: generated.shadows.url,
    highlights_url: generated.highlights.url,
    regions: recipe.regions.map((region) => {
      const choices = palette.filter(
        (colour) =>
          region.palette_mode !== "selected" ||
          region.filament_ids?.includes(colour.id),
      )
      return {
        id: region.id,
        label: region.label,
        mask_url: generated.masks[region.id].url,
        palette: choices,
        default_filament_id:
          region.default_filament_id ?? choices[0]?.id ?? null,
      }
    }),
  }
}
