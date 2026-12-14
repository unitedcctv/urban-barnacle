import {
  Box,
  Container,
  Flex,
  Heading,
  Image,
  Link,
  Text,
  VStack,
} from "@chakra-ui/react"
import { createFileRoute } from "@tanstack/react-router"

import ShopCarousel from "../../components/Common/ShopCarousel"
import tikiLogo from "../../theme/assets/tiki_logo.svg"

export const Route = createFileRoute("/_layout/pop-up-shop")({
  component: PopUpShop,
})

// Retina (2x, 512px) tiles for a crisper map than the standard 256px tiles
// used on the Find Us page
const MAP_LAT = 52.5271653
const MAP_LON = 13.3970453
const MAP_SRC = `https://www.openstreetmap.org/export/embed.html?bbox=${
  MAP_LON - 0.002
},${MAP_LAT - 0.001},${MAP_LON + 0.002},${
  MAP_LAT + 0.001
}&layer=mapnik&marker=${MAP_LAT},${MAP_LON}`

function PopUpShop() {
  return (
    <Container maxW="4xl" py={8}>
      <VStack spacing={5} align="center" textAlign="center">
        <Flex align="center" justify="center" gap={4}>
          <Image src={tikiLogo} alt="" aria-hidden h="2rem" w="auto" />
          <Heading size="lg">Pop-up shop Berlin</Heading>
          <Image src={tikiLogo} alt="" aria-hidden h="2rem" w="auto" />
        </Flex>
        <Text maxW="lg">
          Come and take a look at the ubdm pop-up store in Mitte, August Str. 63{" "}
          <Link href="#about-popup" textDecoration="underline">
            more
          </Link>
        </Text>
        <Text maxW="lg">
          Open Wed – Sat, 13:00 – 19:00
        </Text>
        <ShopCarousel />
        <Box
          as="iframe"
          title="Our location on OpenStreetMap"
          src={MAP_SRC}
          width="80%"
          height="600px"
          border={0}
          borderRadius="md"
          loading="lazy"
          allowFullScreen
          referrerPolicy="no-referrer-when-downgrade"
        />
        <Box as="section" id="about-popup" maxW="lg" scrollMarginTop="6rem">
          <Heading as="h2" size="md" mb={3}>
            What are we doing at the popup?
          </Heading>
          <Text>
            Bold, sculptural 3D-printed stools—made in Berlin and customised for
            you. Think of our stools like your favourite graphic t-shirt: a
            classic, sturdy silhouette transformed into a canvas for vibrant
            patterns, textures, and custom designs. Browse our ready-to-take
            collection in our Mitte studio, or commission a one-of-a-kind piece
            in your colours, patterns, or branding.
          </Text>
        </Box>
      </VStack>
    </Container>
  )
}
