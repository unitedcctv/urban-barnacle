import { Container } from "@chakra-ui/react"
import { createFileRoute, notFound } from "@tanstack/react-router"
import type { StoolColourPublic } from "../../client"
import StoolColourPicker from "../../components/Items/StoolColourPicker"

// A local image proof, available without a product ID or a running backend.
export const Route = createFileRoute("/_layout/stool-preview")({
  beforeLoad: () => {
    if (!import.meta.env.DEV) throw notFound()
  },
  component: StoolPreview,
})

const samples: StoolColourPublic[] = [
  ["Green", "#65df12"],
  ["Yellow", "#d4ee08"],
  ["Red", "#ef3026"],
  ["Blue", "#275d92"],
  ["Cream", "#eee2bf"],
  ["Charcoal", "#161616"],
  ["White", "#fafafa"],
].map(([colour, colour_hex]) => ({
  id: `sample-${colour.toLowerCase()}`,
  colour,
  colour_hex,
  material: "PETG",
  manufacturer: "Sample",
}))

function StoolPreview() {
  return (
    <Container maxW="container.lg" py={8}>
      <StoolColourPicker
        sample
        config={{
          version: 0,
          width: 380,
          height: 684,
          original_url: "/assets/stools/splash/original.png",
          fixed_url: "/assets/stools/splash/details.png",
          shadows_url: "/assets/stools/splash/shadows.png",
          highlights_url: "/assets/stools/splash/highlights.png",
          regions: ["Top", "Body", "Pattern"].map((label, index) => ({
            id: label.toLowerCase(),
            label,
            mask_url: `/assets/stools/splash/${label.toLowerCase()}.png`,
            palette: samples,
            default_filament_id: samples[index].id,
          })),
        }}
      />
    </Container>
  )
}
