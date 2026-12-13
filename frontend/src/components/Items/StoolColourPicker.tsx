import {
  Alert,
  AlertIcon,
  Box,
  Button,
  Grid,
  Heading,
  Image,
  Radio,
  RadioGroup,
  SimpleGrid,
  Spinner,
  Stack,
  Text,
} from "@chakra-ui/react"
import { useQuery } from "@tanstack/react-query"
import { useEffect, useId, useState } from "react"
import { type StoolColourPublic, filamentsReadStoolPalette } from "../../client"
import {
  type StoolDesign,
  type StoolRegion,
  type StoolSelection,
  stoolRegions,
} from "./stoolDesigns"

interface Props {
  design: StoolDesign
  onEnquire?: (colours: Record<StoolRegion, StoolColourPublic>) => void
  // The development proof uses sample colours; products use the public API.
  samplePalette?: StoolColourPublic[]
}

export default function StoolColourPicker({
  design,
  onEnquire,
  samplePalette,
}: Props) {
  const query = useQuery({
    queryKey: ["stool-palette"],
    queryFn: () => filamentsReadStoolPalette({ throwOnError: true }),
    enabled: !samplePalette,
  })
  const palette = samplePalette ?? query.data ?? []
  const [selection, setSelection] = useState<Partial<StoolSelection>>({})
  const [assetState, setAssetState] = useState<"loading" | "ready" | "error">(
    "loading",
  )
  const maskId = useId().replace(/:/g, "")
  const paletteError = !samplePalette && query.isError
  const paletteLoading = !samplePalette && query.isPending
  const colours = Object.fromEntries(
    stoolRegions.map(({ id }, index) => [
      id,
      palette.find((colour) => colour.id === selection[id]) ??
        palette[index % palette.length],
    ]),
  ) as Record<StoolRegion, StoolColourPublic | undefined>

  useEffect(() => {
    let active = true
    setAssetState("loading")
    const names = ["top", "body", "pattern", "shadows", "highlights", "details"]
    Promise.all(
      names.map(
        (name) =>
          new Promise<void>((resolve, reject) => {
            const image = new window.Image()
            image.onload = () => resolve()
            image.onerror = () => reject(new Error("Preview image unavailable"))
            image.src = `${design.assets}/${name}.png`
          }),
      ),
    ).then(
      () => active && setAssetState("ready"),
      () => active && setAssetState("error"),
    )
    return () => {
      active = false
    }
  }, [design.assets])

  // Drop unavailable choices so a refresh cannot resurrect removed selections.
  useEffect(() => {
    if (!query.data && !samplePalette) return
    const available = samplePalette ?? query.data ?? []
    setSelection((previous) => {
      const next = { ...previous }
      let changed = false
      for (const { id } of stoolRegions) {
        if (next[id] && !available.some((colour) => colour.id === next[id])) {
          delete next[id]
          changed = true
        }
      }
      return changed ? next : previous
    })
  }, [query.data, samplePalette])

  const ready =
    !paletteError &&
    !paletteLoading &&
    palette.length > 0 &&
    assetState === "ready"

  return (
    <Box as="section" aria-label="Choose your stool colours" w="full">
      <Stack spacing={2} mb={6}>
        <Heading size="lg">Make it your own</Heading>
        <Text>Choose a colour for the top, body and pattern.</Text>
        {samplePalette && (
          <Text fontSize="sm">
            Image proof with sample colours. These are not a list of available
            materials.
          </Text>
        )}
      </Stack>
      <Grid
        display={{ base: "block", md: "grid" }}
        templateColumns={{ md: "1fr 1fr" }}
        gap={8}
      >
        <Box
          bg="#f3f1ec"
          borderRadius="xl"
          p={{ base: 3, md: 6 }}
          display="flex"
          alignItems="center"
          justifyContent="center"
          position="sticky"
          top={{ base: 2, sm: "72px" }}
          alignSelf="start"
          zIndex={1}
          mb={{ base: 6, md: 0 }}
          sx={{
            "& > svg": {
              width: "100%",
              height: { base: "32vh", md: "min(65vh, 580px)" },
            },
          }}
        >
          {ready ? (
            <svg
              viewBox={`0 0 ${design.width} ${design.height}`}
              role="img"
              aria-label={`${design.name}: ${stoolRegions
                .map(({ id, label }) => `${label} ${colours[id]?.colour}`)
                .join(", ")}`}
            >
              <title>{design.name} colour preview</title>
              <defs>
                {stoolRegions.map(({ id }) => (
                  <mask
                    key={id}
                    id={`${maskId}-${id}`}
                    x="0"
                    y="0"
                    width={design.width}
                    height={design.height}
                    maskUnits="userSpaceOnUse"
                    style={{ maskType: "alpha" }}
                  >
                    <image
                      href={`${design.assets}/${id}.png`}
                      width={design.width}
                      height={design.height}
                    />
                  </mask>
                ))}
              </defs>
              {stoolRegions.map(({ id }) => (
                <rect
                  key={id}
                  width={design.width}
                  height={design.height}
                  fill={colours[id]?.colour_hex}
                  mask={`url(#${maskId}-${id})`}
                />
              ))}
              {["shadows", "highlights", "details"].map((layer) => (
                <image
                  key={layer}
                  href={`${design.assets}/${layer}.png`}
                  width={design.width}
                  height={design.height}
                />
              ))}
            </svg>
          ) : (
            <Image
              src={`${design.assets}/original.png`}
              alt={`${design.name} in its original colours`}
              objectFit="contain"
              maxH={{ base: "32vh", md: "580px" }}
              fallback={<Text>Stool photograph unavailable.</Text>}
            />
          )}
        </Box>
        <Stack spacing={6} justify="center">
          {(paletteLoading || assetState === "loading") && (
            <Box role="status">
              <Spinner size="sm" mr={2} />
              Loading colour preview...
            </Box>
          )}
          {paletteError && (
            <Alert status="error">
              <AlertIcon />
              <Stack>
                <Text>We couldn't load the available colours.</Text>
                <Button onClick={() => query.refetch()} size="sm">
                  Try again
                </Button>
              </Stack>
            </Alert>
          )}
          {!paletteLoading && !paletteError && palette.length === 0 && (
            <Alert status="info">
              <AlertIcon />
              Colour customisation is currently unavailable. Please use the
              product's enquiry button to ask about options.
            </Alert>
          )}
          {assetState === "error" && (
            <Alert status="warning">
              <AlertIcon />
              The colour preview couldn't load. The photograph shows the
              original colours; please reload to try again.
            </Alert>
          )}
          {!paletteError &&
            palette.length > 0 &&
            stoolRegions.map(({ id, label }) => (
              <Box as="fieldset" key={id} minW={0}>
                <Text as="legend" fontWeight="bold" mb={2}>
                  {label}
                </Text>
                <RadioGroup
                  aria-label={`${label} colour`}
                  name={`${maskId}-${id}-colour`}
                  value={colours[id]?.id ?? ""}
                  onChange={(value) =>
                    setSelection((previous) => ({ ...previous, [id]: value }))
                  }
                >
                  <SimpleGrid columns={2} spacing={2}>
                    {palette.map((colour) => (
                      <Radio key={colour.id} value={colour.id} minH="44px">
                        <Box display="flex" gap={2} alignItems="center">
                          <Box
                            aria-hidden="true"
                            bg={colour.colour_hex}
                            boxSize="24px"
                            borderRadius="full"
                            border="1px solid"
                            borderColor="gray.400"
                            flexShrink={0}
                          />
                          <Box overflowWrap="anywhere">
                            <Text fontSize="sm">{colour.colour}</Text>
                            <Text fontSize="xs">
                              {colour.manufacturer} - {colour.material}
                            </Text>
                          </Box>
                        </Box>
                      </Radio>
                    ))}
                  </SimpleGrid>
                </RadioGroup>
              </Box>
            ))}
          <Stack spacing={3}>
            <Button
              variant="outline"
              onClick={() => setSelection({})}
              isDisabled={!ready}
            >
              Reset colours
            </Button>
            {onEnquire && (
              <Button
                variant="primary"
                isDisabled={!ready}
                onClick={() => {
                  if (ready && colours.top && colours.body && colours.pattern) {
                    onEnquire({
                      top: colours.top,
                      body: colours.body,
                      pattern: colours.pattern,
                    })
                  }
                }}
              >
                Enquire about these colours
              </Button>
            )}
            <Text fontSize="sm">
              Colours on screen are approximate. Fluorescent, translucent and
              reflective finishes may look different in person.
            </Text>
          </Stack>
        </Stack>
      </Grid>
    </Box>
  )
}
