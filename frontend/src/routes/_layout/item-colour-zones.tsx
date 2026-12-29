import { Box, Container, Heading, Text } from "@chakra-ui/react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, useNavigate, useSearch } from "@tanstack/react-router"
import { useEffect } from "react"
import { z } from "zod"

import { itemsReadItem } from "../../client/sdk.gen.ts"
import type { UserPublic } from "../../client/types.gen.ts"
import ColourZoneEditor from "../../components/Items/ColourZoneEditor.tsx"

const searchSchema = z.object({
  id: z.string().uuid(),
})

export const Route = createFileRoute("/_layout/item-colour-zones")({
  component: ItemColourZones,
  validateSearch: (search) => searchSchema.parse(search),
})

function ItemColourZones() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { id } = useSearch({ from: Route.id }) as { id: string }
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])

  const isSuperuser = currentUser?.permissions?.includes("superuser")

  useEffect(() => {
    if (currentUser && !isSuperuser) navigate({ to: "/" })
  }, [currentUser, isSuperuser, navigate])

  const { data: item } = useQuery({
    queryKey: ["item", id],
    queryFn: () => itemsReadItem({ path: { id }, throwOnError: true }),
  })

  if (!isSuperuser) {
    return (
      <Container maxW="container.xl" py={8}>
        <Text>Superuser access required.</Text>
      </Container>
    )
  }

  return (
    <Container maxW="container.xl" py={8}>
      <Box mb={6}>
        <Heading size="lg">Colour zones{item?.item?.title ? `: ${item.item.title}` : ""}</Heading>
        <Text color="gray.500" mt={1}>
          Click sample points for each colour zone, tune the tolerance, then
          generate the masks customers use to recolour this product.
        </Text>
      </Box>
      <ColourZoneEditor itemId={id} />
    </Container>
  )
}
