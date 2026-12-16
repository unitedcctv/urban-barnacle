import { Container, Text, VStack } from "@chakra-ui/react"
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
      </VStack>
    </Container>
  )
}
