import { ChevronLeftIcon, ChevronRightIcon } from "@chakra-ui/icons"
import { Box, HStack, IconButton, Image, Text } from "@chakra-ui/react"
import { type KeyboardEvent, useRef, useState } from "react"

const imageFiles = import.meta.glob<string>(
  "../../theme/assets/shop/*.{png,jpg,jpeg,webp,avif}",
  { eager: true, query: "?url", import: "default" },
)

const images = Object.entries(imageFiles)
  .sort(([left], [right]) => {
    const entranceFirst =
      Number(right.endsWith("/shop_entrance.png")) -
      Number(left.endsWith("/shop_entrance.png"))
    return entranceFirst || left.localeCompare(right)
  })
  .map(([path, src], index) => ({
    src,
    alt: path.endsWith("/shop_entrance.png")
      ? "The entrance of the UBDM pop-up shop in Berlin Mitte"
      : `The UBDM pop-up shop in Berlin Mitte, photo ${index + 1}`,
  }))

export default function ShopCarousel() {
  const [index, setIndex] = useState(0)
  const touchStart = useRef<{ x: number; y: number } | null>(null)

  if (images.length === 0) return null

  const move = (direction: number) =>
    setIndex((current) => (current + direction + images.length) % images.length)

  return (
    <Box
      as="section"
      aria-label="Pop-up shop photos"
      aria-roledescription="carousel"
      w="full"
      maxW="md"
      onKeyDown={(event: KeyboardEvent<HTMLElement>) => {
        if (event.altKey || event.ctrlKey || event.metaKey) return
        if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
          event.preventDefault()
          move(event.key === "ArrowLeft" ? -1 : 1)
        } else if (event.key === "Home" || event.key === "End") {
          event.preventDefault()
          setIndex(event.key === "Home" ? 0 : images.length - 1)
        }
      }}
    >
      <Box
        aspectRatio={1}
        w="full"
        sx={{ touchAction: "pan-y" }}
        onTouchStart={(event) => {
          const touch = event.touches[0]
          touchStart.current = { x: touch.clientX, y: touch.clientY }
        }}
        onTouchEnd={(event) => {
          const start = touchStart.current
          touchStart.current = null
          if (!start) return
          const touch = event.changedTouches[0]
          const dx = touch.clientX - start.x
          const dy = touch.clientY - start.y
          if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy)) {
            move(dx < 0 ? 1 : -1)
          }
        }}
        onTouchCancel={() => {
          touchStart.current = null
        }}
      >
        <Image
          key={images[index].src}
          src={images[index].src}
          alt={images[index].alt}
          w="full"
          h="full"
          objectFit="contain"
          draggable={false}
        />
      </Box>
      {images.length > 1 && (
        <HStack justify="center" spacing={5} mt={3}>
          <IconButton
            aria-label="Previous shop photo"
            icon={<ChevronLeftIcon boxSize={6} />}
            onClick={() => move(-1)}
            variant="outline"
            minW="44px"
            minH="44px"
          />
          <Text role="status" aria-live="polite" aria-atomic="true" minW="5rem">
            {index + 1} / {images.length}
          </Text>
          <IconButton
            aria-label="Next shop photo"
            icon={<ChevronRightIcon boxSize={6} />}
            onClick={() => move(1)}
            variant="outline"
            minW="44px"
            minH="44px"
          />
        </HStack>
      )}
    </Box>
  )
}
