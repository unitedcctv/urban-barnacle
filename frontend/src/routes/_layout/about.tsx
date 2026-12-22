import { Container, Heading, ListItem, Text, UnorderedList, VStack } from "@chakra-ui/react"
import { createFileRoute } from "@tanstack/react-router"
import ubdmLogo from "../../theme/assets/ubdm.svg"
export const Route = createFileRoute("/_layout/about")({
  component: About,
})

function About() {
  return (
    <Container maxW="4xl" py={8}>
      <VStack spacing={6} align="flex-start">
          <img
          src={ubdmLogo}
          alt="Urban Barnacle logo"
          style={{
            maxWidth: "360px",
            width: "100%",
            height: "auto",
            alignSelf: "center",
          }}
        />
        <Text textAlign="justify">
          We create unique objects using 3D printing. UBDM is mass-bespoke production. We can customise every piece for you.
        </Text>
        <Heading as="h2" size="md" pt={4}>Furniture &amp; Objects, Printed to Order</Heading>
        <Text textAlign="justify">
          At ubdm, we design and 3D-print small furniture and home objects—from sculpted stools and ambient lighting to textured vases built to anchor a room. Rather than relying on mass-production moulds and warehouse overstock, we make pieces on demand using <strong>Bambu H2 series printers</strong>, pairing precision digital fabrication with the tactile character of layered craft.
        </Text>
        <Heading as="h2" size="md" pt={4}>One-of-a-Kind Designs, Guided by AI</Heading>
        <Text textAlign="justify">
          Sometimes the piece you are picturing simply doesn't exist yet. We use AI-assisted design workflows to turn rough ideas, mood references, and spatial needs into original forms. Whether exploring organic geometries for a lamp shade or generating a bespoke silhouette for a side stool, AI lets us iterate far beyond what off-the-shelf catalogues offer—before we review, refine, and engineer every file for real-world strength and everyday living.
        </Text>
        <Heading as="h2" size="md" pt={4}>Materials Chosen for the Job</Heading>
        <Text textAlign="justify">
          How a piece feels and holds up starts with the filament. We match each object to the polymer that best fits its role:
        </Text>
        <UnorderedList spacing={3} pl={4}>
          <ListItem>
            <strong>PLA</strong> — A plant-derived material prized for crisp surface detail and clean finishes, well suited to decorative vases and indoor lighting.
          </ListItem>
          <ListItem>
            <strong>PETG</strong> — Selected for higher toughness, flexibility, and moisture resistance, making it a dependable choice for functional furniture and higher-wear pieces like stools.
          </ListItem>
          <ListItem>
            <strong>PHA</strong> — A bio-based polymer we incorporate into select designs as we explore lower-impact options engineered to break down more readily than conventional plastics under suitable environmental conditions.
          </ListItem>
        </UnorderedList>
        <Heading as="h2" size="md" pt={4}>Made in Small Runs, Built Around You</Heading>
        <Text textAlign="justify">
          Printing every piece on our Bambu H2 series printers gives us direct control over finish, consistency, and custom sizing—without forcing minimum order quantities or leaving excess stock sitting on shelves. Every lamp, vase, and stool starts as code, gets shaped for your space, and comes off the print bed ready to live with.
        </Text>
        <Text textAlign="justify">
          <strong>Have an idea for a piece you can't find anywhere else?</strong> Browse our current collection, or get in touch to collaborate on a custom design.
        </Text>
      </VStack>
    </Container>
  )
}
