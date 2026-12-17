import { Button, Container, Heading, Text } from "@chakra-ui/react"
import { useQuery } from "@tanstack/react-query"
import { Link, createFileRoute } from "@tanstack/react-router"
import { colourPickersReadDraft, itemsReadItem } from "../../client"
import ColourPickerEditor from "../../components/Items/ColourPickerEditor"

export const Route = createFileRoute("/_layout/item-colours")({
  validateSearch: (search) => ({
    id:
      typeof search.id === "string" &&
      /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i.test(search.id)
        ? search.id
        : "",
  }),
  component: EditorPage,
})

function EditorPage() {
  const { id } = Route.useSearch() as { id: string }
  const item = useQuery({
    queryKey: ["item", id],
    queryFn: () => itemsReadItem({ path: { id }, throwOnError: true }),
    enabled: !!id,
    retry: false,
  })
  const state = useQuery({
    queryKey: ["picker", id],
    queryFn: () =>
      colourPickersReadDraft({ path: { item_id: id }, throwOnError: true }),
    enabled: !!item.data?.can_edit,
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
  })
  return (
    <Container maxW="6xl" py={8}>
      {id && (
        <Link to="/item" search={{ id }}>
          Back to item
        </Link>
      )}
      <Heading my={4} size="lg">
        Colour picker · {item.data?.item.title}
      </Heading>
      {!id ? (
        <Text>Invalid item reference.</Text>
      ) : item.isError || state.isError ? (
        <Text role="alert">
          Item or draft unavailable. Check your login and item reference.{" "}
          <Button onClick={() => window.location.reload()}>Retry</Button>
        </Text>
      ) : item.data && !item.data.can_edit ? (
        <Text role="alert">
          Only the owner or an administrator can edit this item.
        </Text>
      ) : state.data ? (
        <ColourPickerEditor key={id} itemId={id} initial={state.data} />
      ) : (
        <Text role="status">Loading editor…</Text>
      )}
    </Container>
  )
}
