import {
  Alert,
  AlertIcon,
  Box,
  Button,
  Grid,
  Heading,
  Radio,
  RadioGroup,
  SimpleGrid,
  Stack,
  Text,
} from "@chakra-ui/react"
import { useEffect, useState } from "react"
import type { ColourPickerPublic } from "../../client"
import ColourPickerPreview from "./ColourPickerPreview"
import type { ColourSelection } from "./colourPicker"

export default function StoolColourPicker({
  config,
  onEnquire,
  onReady,
  sample = false,
}: {
  config: ColourPickerPublic
  onEnquire?: (colours: ColourSelection) => void
  onReady?: (ready: boolean) => void
  sample?: boolean
}) {
  const [selected, setSelected] = useState<Record<string, string>>({})
  const [assetsReady, setAssetsReady] = useState(false)
  useEffect(() => {
    onReady?.(assetsReady)
    return () => onReady?.(false)
  }, [assetsReady, onReady])
  const colours: ColourSelection = {}
  for (const region of config.regions) {
    const colour =
      region.palette.find((c) => c.id === selected[region.id]) ??
      region.palette.find((c) => c.id === region.default_filament_id) ??
      region.palette[0]
    if (colour) colours[region.id] = colour
  }
  const choicesKey = JSON.stringify(
    config.regions.map((r) => [r.id, r.palette.map((c) => c.id)]),
  )
  useEffect(() => {
    const choices = JSON.parse(choicesKey) as [string, string[]][]
    setSelected((previous) =>
      Object.fromEntries(
        choices
          .filter(([id, values]) => values.includes(previous[id]))
          .map(([id]) => [id, previous[id]]),
      ),
    )
  }, [choicesKey])
  const available =
    config.regions.length > 0 &&
    config.regions.every((r) => r.palette.length > 0)
  return (
    <Box as="section" aria-label="Choose your stool colours" w="full">
      <Heading size="lg" mb={2}>
        Make it your own
      </Heading>
      <Text mb={6}>
        {sample
          ? "Image proof with sample colours. These are not a list of available materials."
          : "Choose a colour for each part of your piece."}
      </Text>
      <Grid
        display={{ base: "block", md: "grid" }}
        templateColumns={{ md: "1fr 1fr" }}
        gap={8}
      >
        <Box
          position="sticky"
          top={{ base: 2, sm: "72px" }}
          alignSelf="start"
          zIndex={1}
          mb={6}
        >
          <ColourPickerPreview
            config={config}
            colours={colours}
            onReady={setAssetsReady}
          />
        </Box>
        <Stack spacing={6}>
          {!available && (
            <Alert status="info">
              <AlertIcon />
              Colour customisation is currently unavailable. Please enquire
              about the available options.
            </Alert>
          )}
          {config.regions.map((region) => (
            <Box as="fieldset" key={region.id} minW={0}>
              <Text as="legend" fontWeight="bold" mb={2}>
                {region.label}
              </Text>
              <RadioGroup
                aria-label={`${region.label} colour`}
                value={colours[region.id]?.id ?? ""}
                onChange={(value) =>
                  setSelected((previous) => ({
                    ...previous,
                    [region.id]: value,
                  }))
                }
              >
                <SimpleGrid columns={2} spacing={2}>
                  {region.palette.map((colour) => (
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
                            {colour.manufacturer} · {colour.material}
                          </Text>
                        </Box>
                      </Box>
                    </Radio>
                  ))}
                </SimpleGrid>
              </RadioGroup>
            </Box>
          ))}
          <Button
            variant="outline"
            onClick={() => setSelected({})}
            isDisabled={!available}
          >
            Reset colours
          </Button>
          {onEnquire && (
            <Button
              variant="primary"
              isDisabled={!available || !assetsReady}
              onClick={() => onEnquire(colours)}
            >
              Enquire about these colours
            </Button>
          )}
          <Text fontSize="sm">
            Colours on screen are approximate. Fluorescent, translucent and
            reflective finishes may look different in person.
          </Text>
        </Stack>
      </Grid>
    </Box>
  )
}
