import { Box, Image, Text } from "@chakra-ui/react"
import { useEffect, useId, useState } from "react"
import type { ColourPickerPublic } from "../../client"
import type { ColourSelection } from "./colourPicker"

export default function ColourPickerPreview({
  config,
  colours,
  onReady,
}: {
  config: ColourPickerPublic
  colours: ColourSelection
  onReady?: (ready: boolean) => void
}) {
  const id = useId().replace(/:/g, "")
  const urls = JSON.stringify([
    ...config.regions.map((region) => region.mask_url),
    config.shadows_url,
    config.highlights_url,
    config.fixed_url,
  ])
  const [loaded, setLoaded] = useState("")
  const [failed, setFailed] = useState("")
  useEffect(() => {
    let active = true
    onReady?.(false)
    Promise.all(
      (JSON.parse(urls) as string[]).map(
        (url) =>
          new Promise<void>((resolve, reject) => {
            const image = new window.Image()
            image.onload = () => resolve()
            image.onerror = () => reject(new Error("Image unavailable"))
            image.src = url
          }),
      ),
    ).then(
      () => {
        if (active) {
          setLoaded(urls)
          onReady?.(true)
        }
      },
      () => {
        if (active) {
          setFailed(urls)
          onReady?.(false)
        }
      },
    )
    return () => {
      active = false
    }
  }, [urls, onReady])
  const ready =
    loaded === urls && config.regions.every((region) => colours[region.id])
  return (
    <Box
      bg="#f3f1ec"
      borderRadius="xl"
      p={{ base: 3, md: 6 }}
      sx={{
        "& > svg": {
          width: "100%",
          height: { base: "32vh", md: "min(65vh, 580px)" },
        },
      }}
    >
      {ready ? (
        <svg
          viewBox={`0 0 ${config.width} ${config.height}`}
          role="img"
          aria-label={`Colour preview: ${config.regions
            .map((region) => `${region.label} ${colours[region.id]?.colour}`)
            .join(", ")}`}
        >
          <title>Selected colour preview</title>
          <defs>
            {config.regions.map((region, index) => (
              <mask
                key={region.id}
                id={`${id}-${index}`}
                maskUnits="userSpaceOnUse"
                x="0"
                y="0"
                width={config.width}
                height={config.height}
                style={{ maskType: "alpha" }}
              >
                <image
                  href={region.mask_url}
                  width={config.width}
                  height={config.height}
                />
              </mask>
            ))}
          </defs>
          {config.regions.map((region, index) => (
            <rect
              key={region.id}
              width={config.width}
              height={config.height}
              fill={colours[region.id]?.colour_hex}
              mask={`url(#${id}-${index})`}
            />
          ))}
          {[config.shadows_url, config.highlights_url, config.fixed_url].map(
            (url, index) => (
              <image
                key={`${index}-${url}`}
                href={url}
                width={config.width}
                height={config.height}
              />
            ),
          )}
        </svg>
      ) : (
        <Image
          src={config.original_url}
          alt="Stool in its original colours"
          objectFit="contain"
          maxH={{ base: "32vh", md: "580px" }}
          fallback={<Text>Photograph unavailable.</Text>}
        />
      )}
      {failed === urls && (
        <Text role="alert" mt={2}>
          The colour preview couldn't load. The photograph shows the original
          colours; please reload to try again.
        </Text>
      )}
      {loaded !== urls && failed !== urls && (
        <Text role="status">Loading colour preview…</Text>
      )}
    </Box>
  )
}
