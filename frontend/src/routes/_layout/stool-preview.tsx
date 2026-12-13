import { Container } from "@chakra-ui/react"
import { createFileRoute, notFound } from "@tanstack/react-router"
import type { StoolColourPublic } from "../../client"
import StoolColourPicker from "../../components/Items/StoolColourPicker"
import { splashStool } from "../../components/Items/stoolDesigns"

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
      <StoolColourPicker design={splashStool} samplePalette={samples} />
    </Container>
  )
}
