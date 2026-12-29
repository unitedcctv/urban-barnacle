import {
  Box,
  Button,
  Divider,
  FormControl,
  FormLabel,
  HStack,
  Heading,
  Input,
  Slider,
  SliderFilledTrack,
  SliderThumb,
  SliderTrack,
  Text,
  VStack,
  useColorModeValue,
} from "@chakra-ui/react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useRef, useState } from "react"
import {
  colourPickersDeleteColourPicker,
  colourPickersGenerateColourPicker,
  colourPickersReadColourPicker,
} from "../../client/sdk.gen.ts"
import type { ItemColourPickerPublic } from "../../client/types.gen.ts"
import useCustomToast from "../../hooks/useCustomToast"

export type ZoneDraft = {
  id: string
  label: string
  samples: { x: number; y: number }[]
  tolerance: number
}

const ZONE_TINTS = ["#e53e3e", "#3182ce", "#38a169", "#dd6b20", "#805ad5"]

function defaultZones(): ZoneDraft[] {
  return [
    { id: "zone-1", label: "Zone 1", samples: [], tolerance: 1.0 },
    { id: "zone-2", label: "Zone 2", samples: [], tolerance: 1.0 },
    { id: "zone-3", label: "Zone 3", samples: [], tolerance: 1.0 },
  ]
}

function zonesFromPicker(picker: ItemColourPickerPublic): ZoneDraft[] {
  const recipeZones = (picker.recipe as { zones?: ZoneDraft[] }).zones
  if (!recipeZones?.length) return defaultZones()
  return recipeZones.map((zone) => ({
    id: zone.id,
    label: zone.label,
    samples: zone.samples ?? [],
    tolerance: zone.tolerance ?? 1.0,
  }))
}

export default function ColourZoneEditor({ itemId }: { itemId: string }) {
  const showToast = useCustomToast()
  const queryClient = useQueryClient()
  const [zones, setZones] = useState<ZoneDraft[]>(defaultZones)
  const [activeZone, setActiveZone] = useState(0)
  const [file, setFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [showOverlay, setShowOverlay] = useState(true)
  const [outline, setOutline] = useState<{ x: number; y: number }[]>([])
  const [mode, setMode] = useState<"sample" | "outline">("sample")
  const imageRef = useRef<HTMLImageElement>(null)
  const borderColor = useColorModeValue("gray.200", "gray.600")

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

  // Hydrate the editor from the stored recipe once the picker loads.
  useEffect(() => {
    if (picker) {
      setZones(zonesFromPicker(picker))
      const foreground = (picker.recipe as { foreground?: { x: number; y: number }[] }).foreground
      if (foreground?.length) setOutline(foreground)
    }
  }, [picker])

  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    setPreviewUrl(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  const imageUrl = previewUrl ?? picker?.source_url ?? null
  const stats = (picker?.recipe as { stats?: { coverage?: Record<string, number>; unassigned_fraction?: number } })?.stats

  const generateMutation = useMutation({
    mutationFn: () =>
      colourPickersGenerateColourPicker({
        path: { item_id: itemId },
        body: {
          recipe: JSON.stringify({
            zones: zones.map(({ id, label, samples, tolerance }) => ({
              id,
              label,
              samples,
              tolerance,
            })),
            foreground: outline,
          }),
          file: file ?? undefined,
        },
        throwOnError: true,
      }),
    onSuccess: () => {
      showToast("Colour zones generated", "The masks were generated and saved.", "success")
      setFile(null)
      queryClient.invalidateQueries({ queryKey: ["colour-picker", itemId] })
    },
    onError: (error) => {
      const detail = (error as { detail?: string })?.detail
      showToast("Generation failed", detail ?? "The masks could not be generated.", "error")
    },
  })

  const deleteMutation = useMutation({
    mutationFn: () =>
      colourPickersDeleteColourPicker({
        path: { item_id: itemId },
        throwOnError: true,
      }),
    onSuccess: () => {
      showToast("Colour picker deleted", "", "success")
      setZones(defaultZones())
      queryClient.invalidateQueries({ queryKey: ["colour-picker", itemId] })
    },
  })

  const addSample = (event: React.MouseEvent<HTMLImageElement>) => {
    const rect = imageRef.current?.getBoundingClientRect()
    if (!rect) return
    const x = (event.clientX - rect.left) / rect.width
    const y = (event.clientY - rect.top) / rect.height
    if (x < 0 || x > 1 || y < 0 || y > 1) return
    if (mode === "outline") {
      setOutline((current) => [...current, { x, y }])
      return
    }
    setZones((current) =>
      current.map((zone, index) =>
        index === activeZone
          ? { ...zone, samples: [...zone.samples, { x, y }] }
          : zone,
      ),
    )
  }

  const removeSample = (zoneIndex: number, sampleIndex: number) => {
    setZones((current) =>
      current.map((zone, index) =>
        index === zoneIndex
          ? { ...zone, samples: zone.samples.filter((_, i) => i !== sampleIndex) }
          : zone,
      ),
    )
  }

  const canGenerate =
    imageUrl != null &&
    zones.length > 0 &&
    zones.every((zone) => zone.samples.length > 0) &&
    (file != null || picker != null) &&
    !generateMutation.isPending

  return (
    <HStack align="flex-start" spacing={8} w="full">
      {/* Image area */}
      <Box flex="1" minW="300px">
        {imageUrl ? (
          <Box position="relative" display="inline-block" maxW="100%">
            <img
              ref={imageRef}
              src={imageUrl}
              alt="Colour zone source"
              crossOrigin="anonymous"
              onClick={addSample}
              style={{
                display: "block",
                maxWidth: "100%",
                maxHeight: "70vh",
                cursor: "crosshair",
              }}
            />
            {/* Mask overlay preview, tinted per zone */}
            {showOverlay &&
              picker &&
              picker.zones.map((zone, index) => (
                <Box
                  key={zone.id}
                  position="absolute"
                  inset={0}
                  style={{
                    backgroundColor: ZONE_TINTS[index % ZONE_TINTS.length],
                    WebkitMaskImage: `url(${zone.mask_url})`,
                    maskImage: `url(${zone.mask_url})`,
                    WebkitMaskSize: "100% 100%",
                    maskSize: "100% 100%",
                    opacity: 0.45,
                    pointerEvents: "none",
                  }}
                />
              ))}
            {/* Sample pins */}
            {zones.map((zone, zoneIndex) =>
              zone.samples.map((sample, sampleIndex) => (
                <Box
                  key={`${zone.id}-${sampleIndex}`}
                  position="absolute"
                  left={`${sample.x * 100}%`}
                  top={`${sample.y * 100}%`}
                  transform="translate(-50%, -50%)"
                  w="14px"
                  h="14px"
                  borderRadius="full"
                  bg={ZONE_TINTS[zoneIndex % ZONE_TINTS.length]}
                  border="2px solid white"
                  cursor="pointer"
                  title={`${zone.label} sample — click to remove`}
                  onClick={(e) => {
                    e.stopPropagation()
                    removeSample(zoneIndex, sampleIndex)
                  }}
                />
              )),
            )}
            {outline.length > 0 && (
              <svg
                style={{
                  position: "absolute",
                  inset: 0,
                  width: "100%",
                  height: "100%",
                  pointerEvents: "none",
                }}
                viewBox="0 0 1 1"
                preserveAspectRatio="none"
              >
                <polygon
                  points={outline.map((p) => `${p.x},${p.y}`).join(" ")}
                  fill="rgba(255,255,255,0.08)"
                  stroke="#e53e3e"
                  strokeWidth="0.004"
                  strokeDasharray="0.01"
                />
                {outline.map((p, i) => (
                  <circle key={i} cx={p.x} cy={p.y} r="0.006" fill="#e53e3e" />
                ))}
              </svg>
            )}
          </Box>
        ) : (
          <Box
            border="2px dashed"
            borderColor={borderColor}
            borderRadius="md"
            p={12}
            textAlign="center"
          >
            <Text>Upload a product photo to begin.</Text>
          </Box>
        )}
        {imageUrl && (
          <Text fontSize="sm" color="gray.500" mt={2}>
            Click the image to add a sample point for the active zone. Click a
            pin to remove it.
          </Text>
        )}
      </Box>

      {/* Controls */}
      <VStack flex="1" minW="280px" maxW="420px" align="stretch" spacing={4}>
        <FormControl>
          <FormLabel>Source photo</FormLabel>
          <Input
            type="file"
            accept="image/png,image/jpeg,image/webp"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            p={1}
          />
          {picker && !file && (
            <Text fontSize="sm" color="gray.500" mt={1}>
              Using the stored source image. Choose a file to replace it.
            </Text>
          )}
        </FormControl>

        <Divider />

        <HStack>
          <Button
            size="sm"
            variant={mode === "sample" ? "solid" : "outline"}
            colorScheme={mode === "sample" ? "blue" : undefined}
            onClick={() => setMode("sample")}
          >
            Sample zones
          </Button>
          <Button
            size="sm"
            variant={mode === "outline" ? "solid" : "outline"}
            colorScheme={mode === "outline" ? "blue" : undefined}
            onClick={() => setMode("outline")}
          >
            Draw outline
          </Button>
          {outline.length > 0 && (
            <Button size="sm" variant="ghost" onClick={() => setOutline([])}>
              Clear outline ({outline.length})
            </Button>
          )}
        </HStack>
        {mode === "outline" && (
          <Text fontSize="sm" color="gray.500">
            Click around the product edge. Everything outside the outline is
            excluded — use this to protect the background.
          </Text>
        )}

        <Heading size="sm">Zones</Heading>
        {zones.map((zone, index) => (
          <Box
            key={zone.id}
            border="1px solid"
            borderColor={index === activeZone ? "blue.400" : borderColor}
            borderRadius="md"
            p={3}
            cursor="pointer"
            onClick={() => setActiveZone(index)}
          >
            <HStack spacing={3}>
              <Box
                w="14px"
                h="14px"
                borderRadius="full"
                bg={ZONE_TINTS[index % ZONE_TINTS.length]}
                flexShrink={0}
              />
              <Input
                size="sm"
                value={zone.label}
                onClick={(e) => e.stopPropagation()}
                onChange={(e) =>
                  setZones((current) =>
                    current.map((z, i) =>
                      i === index ? { ...z, label: e.target.value } : z,
                    ),
                  )
                }
              />
              <Text fontSize="sm" whiteSpace="nowrap">
                {zone.samples.length} sample{zone.samples.length === 1 ? "" : "s"}
              </Text>
              {zones.length > 1 && (
                <Button
                  size="xs"
                  variant="ghost"
                  onClick={(e) => {
                    e.stopPropagation()
                    setZones((current) => current.filter((_, i) => i !== index))
                    setActiveZone(0)
                  }}
                >
                  Remove
                </Button>
              )}
            </HStack>
            <HStack mt={2} spacing={3} onClick={(e) => e.stopPropagation()}>
              <Text fontSize="sm" whiteSpace="nowrap">
                Tolerance {zone.tolerance.toFixed(1)}
              </Text>
              <Slider
                min={0.2}
                max={3}
                step={0.1}
                value={zone.tolerance}
                onChange={(value) =>
                  setZones((current) =>
                    current.map((z, i) =>
                      i === index ? { ...z, tolerance: value } : z,
                    ),
                  )
                }
              >
                <SliderTrack>
                  <SliderFilledTrack />
                </SliderTrack>
                <SliderThumb />
              </Slider>
            </HStack>
          </Box>
        ))}
        {zones.length < 5 && (
          <Button
            size="sm"
            variant="outline"
            onClick={() =>
              setZones((current) => [
                ...current,
                {
                  id: `zone-${Date.now()}`,
                  label: `Zone ${current.length + 1}`,
                  samples: [],
                  tolerance: 1.0,
                },
              ])
            }
          >
            Add zone
          </Button>
        )}

        <Divider />

        {stats && (
          <Box fontSize="sm">
            <Text fontWeight="bold">Last generation coverage</Text>
            {picker?.zones.map((zone) => (
              <Text key={zone.id}>
                {zone.label}: {Math.round((stats.coverage?.[zone.id] ?? 0) * 100)}%
              </Text>
            ))}
            <Text>
              Unassigned: {Math.round((stats.unassigned_fraction ?? 0) * 100)}%
            </Text>
          </Box>
        )}

        <HStack>
          <Button
            colorScheme="blue"
            isDisabled={!canGenerate}
            isLoading={generateMutation.isPending}
            onClick={() => generateMutation.mutate()}
          >
            Generate masks
          </Button>
          {picker && (
            <>
              <Button size="md" variant="outline" onClick={() => setShowOverlay((v) => !v)}>
                {showOverlay ? "Hide overlay" : "Show overlay"}
              </Button>
              <Button
                colorScheme="red"
                variant="outline"
                isLoading={deleteMutation.isPending}
                onClick={() => {
                  if (window.confirm("Delete this colour picker?")) {
                    deleteMutation.mutate()
                  }
                }}
              >
                Delete
              </Button>
            </>
          )}
        </HStack>
        {!zones.every((z) => z.samples.length > 0) && (
          <Text fontSize="sm" color="orange.500">
            Every zone needs at least one sample point.
          </Text>
        )}
      </VStack>
    </HStack>
  )
}
