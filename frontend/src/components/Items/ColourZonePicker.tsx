import {
  Box,
  Button,
  HStack,
  Modal,
  ModalBody,
  ModalCloseButton,
  ModalContent,
  ModalHeader,
  ModalOverlay,
  Text,
  VStack,
  useDisclosure,
} from "@chakra-ui/react"
import { useQuery } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useEffect, useMemo, useRef, useState } from "react"
import {
  colourPickersReadColourPicker,
  filamentsReadMaterialColours,
} from "../../client/sdk.gen.ts"
import type {
  ItemColourPickerPublic,
  MaterialColourPublic,
} from "../../client/types.gen.ts"
import {
  type FilamentProduct,
  PRODUCT_LABELS,
} from "../../filamentProducts.ts"

const RING_COLORS = {
  ubdm: "green.400",
  eu: "yellow.400",
  unavailable: "red.400",
} as const

function hexToRgb(hex: string): [number, number, number] {
  return [
    parseInt(hex.slice(1, 3), 16),
    parseInt(hex.slice(3, 5), 16),
    parseInt(hex.slice(5, 7), 16),
  ]
}

function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.crossOrigin = "anonymous"
    img.onload = () => resolve(img)
    img.onerror = () => reject(new Error(`Failed to load ${url}`))
    img.src = url
  })
}

function luminance(r: number, g: number, b: number): number {
  return (0.299 * r + 0.587 * g + 0.114 * b) / 255
}

/** Recolour zones on a canvas, scaling the target colour by the original
 *  pixel luminance so print texture (layer lines, shading) survives. */
function paintZones(
  canvas: HTMLCanvasElement,
  source: HTMLImageElement,
  masks: Map<string, ImageData>,
  refLums: Map<string, number>,
  selection: Record<string, string | null>,
  width: number,
  height: number,
) {
  const ctx = canvas.getContext("2d")
  if (!ctx) return
  canvas.width = width
  canvas.height = height
  ctx.drawImage(source, 0, 0, width, height)
  const active = Object.entries(selection).filter(([, hex]) => hex)
  if (!active.length) return
  const frame = ctx.getImageData(0, 0, width, height)
  const px = frame.data
  for (const [zoneId, hex] of active) {
    const mask = masks.get(zoneId)
    const ref = refLums.get(zoneId)
    if (!mask || !ref || !hex) continue
    const [tr, tg, tb] = hexToRgb(hex)
    const mp = mask.data
    for (let i = 0; i < px.length; i += 4) {
      const w = mp[i + 3] / 255
      if (w === 0) continue
      const lum = luminance(px[i], px[i + 1], px[i + 2])
      const scale = Math.min(lum / ref, 2.5)
      px[i] = px[i] * (1 - w) + Math.min(tr * scale, 255) * w
      px[i + 1] = px[i + 1] * (1 - w) + Math.min(tg * scale, 255) * w
      px[i + 2] = px[i + 2] * (1 - w) + Math.min(tb * scale, 255) * w
    }
  }
  ctx.putImageData(frame, 0, 0)
}

export default function ColourZonePicker({
  itemId,
  products,
}: {
  itemId: string
  products: FilamentProduct[]
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const assetsRef = useRef<{
    source: HTMLImageElement
    masks: Map<string, ImageData>
    refLums: Map<string, number>
  } | null>(null)
  const selectionRef = useRef<Record<string, string | null>>({})
  const pickerRef = useRef<ItemColourPickerPublic | null>(null)
  const [selection, setSelection] = useState<Record<string, string | null>>({})
  const [assets, setAssets] = useState<{
    source: HTMLImageElement
    masks: Map<string, ImageData>
    refLums: Map<string, number>
  } | null>(null)
  const [pixelAccess, setPixelAccess] = useState(true)
  const { isOpen, onOpen, onClose } = useDisclosure()
  const navigate = useNavigate()

  const { data: picker } = useQuery({
    queryKey: ["colour-picker", itemId],
    queryFn: async () => {
      try {
        return await colourPickersReadColourPicker({
          path: { item_id: itemId },
          throwOnError: true,
        })
      } catch {
        return null
      }
    },
  })

  const { data: palette } = useQuery({
    queryKey: ["material-colours", products],
    queryFn: () =>
      filamentsReadMaterialColours({
        query: { products },
        throwOnError: true,
      }),
    enabled: products.length > 0,
  })

  const colours = useMemo(() => {
    if (!palette) return []
    const seen = new Set<string>()
    return palette.filter((colour) => {
      const key = colour.colour_hex.toLowerCase()
      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
  }, [palette])

  // Load the source image and zone masks, precompute per-zone reference luminance.
  useEffect(() => {
    if (!picker) return
    let cancelled = false
    ;(async () => {
      try {
        const source = await loadImage(picker.source_url)
        const width = picker.width
        const height = picker.height
        const masks = new Map<string, ImageData>()
        const refLums = new Map<string, number>()

        const base = document.createElement("canvas")
        base.width = width
        base.height = height
        const baseCtx = base.getContext("2d", { willReadFrequently: true })
        if (!baseCtx) return
        baseCtx.drawImage(source, 0, 0, width, height)
        const original = baseCtx.getImageData(0, 0, width, height)

        for (const zone of picker.zones) {
          const maskImg = await loadImage(zone.mask_url)
          const mc = document.createElement("canvas")
          mc.width = width
          mc.height = height
          const mctx = mc.getContext("2d", { willReadFrequently: true })
          if (!mctx) continue
          mctx.drawImage(maskImg, 0, 0, width, height)
          const maskData = mctx.getImageData(0, 0, width, height)
          masks.set(zone.id, maskData)

          // Mean luminance of strongly-masked pixels = the recolour reference.
          let sum = 0
          let weight = 0
          for (let i = 0; i < maskData.data.length; i += 4) {
            const w = maskData.data[i + 3] / 255
            if (w < 0.5) continue
            sum +=
              luminance(
                original.data[i],
                original.data[i + 1],
                original.data[i + 2],
              ) * w
            weight += w
          }
          refLums.set(zone.id, weight > 0 ? Math.max(sum / weight, 0.05) : 0.5)
        }
        if (!cancelled) setAssets({ source, masks, refLums })
      } catch {
        if (!cancelled) setPixelAccess(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [picker])

  // Keep mutable refs in sync so the canvas callback ref can repaint on mount.
  assetsRef.current = assets
  selectionRef.current = selection
  pickerRef.current = picker ?? null

  const repaint = () => {
    const currentAssets = assetsRef.current
    const currentPicker = pickerRef.current
    if (!currentAssets || !canvasRef.current || !currentPicker) return
    paintZones(
      canvasRef.current,
      currentAssets.source,
      currentAssets.masks,
      currentAssets.refLums,
      selectionRef.current,
      currentPicker.width,
      currentPicker.height,
    )
  }

  // Repaint whenever the selection or assets change.
  useEffect(() => {
    repaint()
  }, [assets, selection, picker, isOpen])

  if (!picker || products.length === 0 || !colours.length) return null

  // Zones with a chosen colour, resolved to palette entries for the names.
  const chosen = picker.zones
    .map((zone) => {
      const hex = selection[zone.id]
      if (!hex) return null
      const colour = colours.find(
        (c) => c.colour_hex.toLowerCase() === hex.toLowerCase(),
      )
      return { zone, hex, name: colour?.colour ?? hex }
    })
    .filter((entry): entry is NonNullable<typeof entry> => entry != null)

  const enquire = () => {
    const lines = chosen.map(
      ({ zone, name, hex }) => `${zone.label}: ${name} (${hex})`,
    )
    navigate({
      to: "/contact",
      search: {
        subject: "Custom colour combination enquiry",
        message: [
          "I'd like to enquire about the following colour combination:",
          "",
          ...lines,
          "",
          "Please let me know about availability, pricing and lead time.",
        ].join("\n"),
      },
    })
  }

  return (
    <>
      <HStack mt={4} spacing={4} align="center" flexWrap="wrap">
        <Button variant="primary" onClick={onOpen}>
          Choose your colours
        </Button>
        {chosen.length > 0 && (
          <Button variant="outline" onClick={enquire}>
            Enquire about these colours
          </Button>
        )}
      </HStack>
      {chosen.length > 0 && (
        <VStack align="start" spacing={1} mt={2}>
          {chosen.map(({ zone, hex, name }) => (
            <HStack key={zone.id} spacing={2}>
              <Box
                w="14px"
                h="14px"
                borderRadius="sm"
                bg={hex}
                border="1px solid"
                borderColor="blackAlpha.300"
              />
              <Text fontSize="sm">
                {zone.label}: {name}
              </Text>
            </HStack>
          ))}
        </VStack>
      )}
      <Modal isOpen={isOpen} onClose={onClose} size="3xl" scrollBehavior="inside">
        <ModalOverlay />
        <ModalContent>
          <ModalHeader>Choose your colours</ModalHeader>
          <ModalCloseButton />
          <ModalBody pb={6}>
    <VStack align="stretch" spacing={4}>
      <Box maxW="500px" mx="auto">
        {pixelAccess ? (
          <canvas
            ref={(el) => {
              canvasRef.current = el
              if (el) repaint()
            }}
            style={{ width: "100%", height: "auto", display: "block" }}
          />
        ) : (
          <img
            src={picker.source_url}
            alt={picker.item_id}
            style={{ width: "100%", height: "auto", display: "block" }}
          />
        )}
      </Box>
      {picker.zones.map((zone) => (
        <Box key={zone.id}>
          <Text fontSize="sm" fontWeight="semibold" mb={1}>
            {zone.label}
            {zone.product && (
              <Text as="span" fontWeight="normal" color="gray.500">
                {" "}
                — {PRODUCT_LABELS[zone.product as FilamentProduct] ?? zone.product}
              </Text>
            )}
            {selection[zone.id] && (
              <Text
                as="span"
                fontSize="xs"
                color="blue.500"
                ml={2}
                cursor="pointer"
                onClick={() =>
                  setSelection((current) => ({ ...current, [zone.id]: null }))
                }
              >
                reset
              </Text>
            )}
          </Text>
          <HStack spacing={2} flexWrap="wrap">
            {colours
              .filter((colour) => !zone.product || colour.product === zone.product)
              .map((colour) => (
              <ZoneSwatch
                key={colour.colour_hex}
                colour={colour}
                selected={selection[zone.id]?.toLowerCase() === colour.colour_hex.toLowerCase()}
                onClick={() =>
                  setSelection((current) => ({
                    ...current,
                    [zone.id]: colour.colour_hex,
                  }))
                }
              />
              ))}
          </HStack>
        </Box>
      ))}
    </VStack>
          </ModalBody>
        </ModalContent>
      </Modal>
    </>
  )
}

function ZoneSwatch({
  colour,
  selected,
  onClick,
}: {
  colour: MaterialColourPublic
  selected: boolean
  onClick: () => void
}) {
  return (
    <VStack
      spacing={0.5}
      as="button"
      onClick={onClick}
      title={`${colour.colour} — ${
        colour.availability === "ubdm"
          ? "In stock at UBDM"
          : colour.availability === "eu"
            ? "In stock at Bambu Lab"
            : "Currently unavailable"
      }`}
    >
      <Box
        w="8px"
        h="8px"
        borderRadius="full"
        bg={RING_COLORS[colour.availability]}
      />
      <Box
        w="22px"
        h="22px"
        borderRadius="sm"
        bg={colour.colour_hex}
        border={selected ? "3px solid" : "1px solid"}
        borderColor={selected ? "blue.400" : "gray.300"}
      />
    </VStack>
  )
}

export function useItemColourPicker(itemId: string) {
  return useQuery<ItemColourPickerPublic | null>({
    queryKey: ["colour-picker", itemId],
    queryFn: async () => {
      try {
        return await colourPickersReadColourPicker({
          path: { item_id: itemId },
          throwOnError: true,
        })
      } catch {
        return null
      }
    },
  })
}
