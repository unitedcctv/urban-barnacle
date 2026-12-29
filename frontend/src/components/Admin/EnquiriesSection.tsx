import {
  AlertDialog,
  AlertDialogBody,
  AlertDialogContent,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogOverlay,
  Badge,
  Box,
  Button,
  FormControl,
  FormLabel,
  Grid,
  Heading,
  HStack,
  Input,
  Modal,
  ModalBody,
  ModalCloseButton,
  ModalContent,
  ModalFooter,
  ModalHeader,
  ModalOverlay,
  Select,
  Skeleton,
  Table,
  TableContainer,
  Tbody,
  Td,
  Text,
  Textarea,
  Th,
  Thead,
  Tr,
  VStack,
} from "@chakra-ui/react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect, useRef, useState } from "react"

import {
  enquiriesReadEnquiries,
  enquiriesReadEnquiryAnalysis,
  enquiriesReanalyseEnquiry,
  enquiriesRespondToEnquiry,
  enquiriesUpdateEnquiryAnalysis,
} from "../../client/sdk.gen"
import type { EnquiryAdminPublic } from "../../client/types.gen"
import useCustomToast from "../../hooks/useCustomToast"
import { handleError } from "../../utils"

const ANALYSIS_STATUS_COLORS: Record<string, string> = {
  pending: "yellow",
  completed: "green",
  failed: "red",
  sent: "blue",
  dismissed: "gray",
}

const SCALAR_FIELDS: {
  key: string
  label: string
  kind?: "text" | "number" | "textarea" | "select"
  options?: string[]
}[] = [
  {
    key: "customer_type",
    label: "Customer type",
    kind: "select",
    options: ["commercial", "residential", "other", "unknown"],
  },
  { key: "project", label: "Project" },
  { key: "location", label: "Location" },
  { key: "product", label: "Product" },
  { key: "quantity", label: "Quantity", kind: "number" },
  { key: "requested_height_mm", label: "Requested height (mm)", kind: "number" },
  { key: "colour", label: "Colour" },
  { key: "delivery_deadline", label: "Delivery deadline" },
  {
    key: "requested_action",
    label: "Requested action",
    kind: "select",
    options: ["quotation", "order", "custom", "information", "other", "unknown"],
  },
  { key: "summary", label: "Summary", kind: "textarea" },
]

const LIST_FIELDS = [
  { key: "missing_information", label: "Missing information" },
  { key: "technical_review", label: "Technical review" },
] as const

type Extraction = Record<string, unknown>

const toExtraction = (raw: Extraction | null | undefined): Extraction => {
  const base: Extraction = {}
  for (const { key } of SCALAR_FIELDS) base[key] = raw?.[key] ?? ""
  for (const { key } of LIST_FIELDS) {
    const value = raw?.[key]
    base[key] = Array.isArray(value) ? value.join(", ") : ""
  }
  return base
}

const fromExtraction = (form: Extraction): Extraction => {
  const out: Extraction = { ...form }
  for (const { key } of LIST_FIELDS) {
    const raw = String(form[key] ?? "")
    out[key] = raw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean)
  }
  for (const { key, kind } of SCALAR_FIELDS) {
    const value = form[key]
    if (kind === "number") {
      out[key] = value === "" || value == null ? null : Number(value)
    } else {
      out[key] = value === "" ? null : value
    }
  }
  return out
}

function AnalysisStatusBadge({ status }: { status?: string | null }) {
  if (!status) return <Badge colorScheme="gray">not analysed</Badge>
  return (
    <Badge colorScheme={ANALYSIS_STATUS_COLORS[status] ?? "gray"}>{status}</Badge>
  )
}

function EnquiryReviewModal({
  enquiry,
  onClose,
}: {
  enquiry: EnquiryAdminPublic | null
  onClose: () => void
}) {
  const isOpen = enquiry !== null
  const queryClient = useQueryClient()
  const showToast = useCustomToast()
  const cancelRef = useRef<HTMLButtonElement | null>(null)

  const { data: analysis, isPending } = useQuery({
    queryKey: ["enquiryAnalysis", enquiry?.id],
    queryFn: () =>
      enquiriesReadEnquiryAnalysis({
        path: { enquiry_id: enquiry!.id },
        throwOnError: true,
      }),
    enabled: isOpen,
  })

  const [extraction, setExtraction] = useState<Extraction>({})
  const [draftSubject, setDraftSubject] = useState("")
  const [draftBody, setDraftBody] = useState("")
  const [confirmSendOpen, setConfirmSendOpen] = useState(false)

  useEffect(() => {
    if (analysis) {
      setExtraction(toExtraction(analysis.extraction as Extraction))
      setDraftSubject(analysis.draft_subject ?? "")
      setDraftBody(analysis.draft_body ?? "")
    } else {
      setExtraction({})
      setDraftSubject("")
      setDraftBody("")
    }
  }, [analysis])

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["enquiries"] })
    queryClient.invalidateQueries({ queryKey: ["enquiryAnalysis", enquiry?.id] })
  }

  const reanalyseMutation = useMutation({
    mutationFn: () =>
      enquiriesReanalyseEnquiry({
        path: { enquiry_id: enquiry!.id },
        throwOnError: true,
      }),
    onSuccess: () => {
      showToast("Analysis", "Enquiry re-analysed.", "success")
      invalidate()
    },
    onError: (err: unknown) => handleError(err, showToast),
  })

  const saveMutation = useMutation({
    mutationFn: () =>
      enquiriesUpdateEnquiryAnalysis({
        path: { enquiry_id: enquiry!.id },
        body: {
          extraction: fromExtraction(extraction),
          draft_subject: draftSubject || null,
          draft_body: draftBody || null,
        },
        throwOnError: true,
      }),
    onSuccess: () => {
      showToast("Saved", "Analysis and draft updated.", "success")
      invalidate()
    },
    onError: (err: unknown) => handleError(err, showToast),
  })

  const respondMutation = useMutation({
    mutationFn: () =>
      enquiriesRespondToEnquiry({
        path: { enquiry_id: enquiry!.id },
        body: { subject: draftSubject, body: draftBody },
        throwOnError: true,
      }),
    onSuccess: () => {
      showToast("Sent", "Reply sent to the customer.", "success")
      setConfirmSendOpen(false)
      invalidate()
      onClose()
    },
    onError: (err: unknown) => handleError(err, showToast),
  })

  const canSend =
    analysis?.status === "completed" && draftSubject.trim() && draftBody.trim()

  return (
    <>
      <Modal isOpen={isOpen} onClose={onClose} size="4xl" scrollBehavior="inside">
        <ModalOverlay />
        <ModalContent>
          <ModalHeader>
            <VStack align="start" spacing={1}>
              <Text>{enquiry?.name} — {enquiry?.email}</Text>
              <HStack>
                <AnalysisStatusBadge status={analysis?.status ?? enquiry?.analysis_status} />
                {enquiry?.missing_information_count ? (
                  <Badge colorScheme="orange">
                    {enquiry.missing_information_count} missing
                  </Badge>
                ) : null}
              </HStack>
            </VStack>
          </ModalHeader>
          <ModalCloseButton />
          <ModalBody>
            {isPending ? (
              <Skeleton height="200px" />
            ) : (
              <VStack align="stretch" spacing={6}>
                <Box>
                  <Text fontSize="sm" fontWeight="bold" mb={1}>
                    Original message{enquiry?.subject ? ` — ${enquiry.subject}` : ""}
                  </Text>
                  <Box
                    whiteSpace="pre-wrap"
                    bg="blackAlpha.50"
                    p={3}
                    borderRadius="md"
                    fontSize="sm"
                  >
                    {enquiry?.message}
                  </Box>
                </Box>

                {analysis?.status === "failed" && (
                  <Box color="red.500" fontSize="sm">
                    Analysis failed: {analysis.error}
                  </Box>
                )}

                <Box>
                  <Heading size="sm" mb={3}>
                    Extracted requirements
                  </Heading>
                  <Grid templateColumns={{ base: "1fr", md: "1fr 1fr" }} gap={3}>
                    {SCALAR_FIELDS.map(({ key, label, kind, options }) => (
                      <FormControl key={key}>
                        <FormLabel fontSize="xs">{label}</FormLabel>
                        {kind === "select" ? (
                          <Select
                            size="sm"
                            value={String(extraction[key] ?? "")}
                            onChange={(e) =>
                              setExtraction((prev) => ({
                                ...prev,
                                [key]: e.target.value,
                              }))
                            }
                          >
                            <option value="">—</option>
                            {(options ?? []).map((o) => (
                              <option key={o} value={o}>
                                {o}
                              </option>
                            ))}
                          </Select>
                        ) : kind === "textarea" ? (
                          <Textarea
                            size="sm"
                            rows={2}
                            value={String(extraction[key] ?? "")}
                            onChange={(e) =>
                              setExtraction((prev) => ({
                                ...prev,
                                [key]: e.target.value,
                              }))
                            }
                          />
                        ) : (
                          <Input
                            size="sm"
                            type={kind === "number" ? "number" : "text"}
                            value={String(extraction[key] ?? "")}
                            onChange={(e) =>
                              setExtraction((prev) => ({
                                ...prev,
                                [key]: e.target.value,
                              }))
                            }
                          />
                        )}
                      </FormControl>
                    ))}
                    {LIST_FIELDS.map(({ key, label }) => (
                      <FormControl key={key}>
                        <FormLabel fontSize="xs">{label} (comma separated)</FormLabel>
                        <Input
                          size="sm"
                          value={String(extraction[key] ?? "")}
                          onChange={(e) =>
                            setExtraction((prev) => ({
                              ...prev,
                              [key]: e.target.value,
                            }))
                          }
                        />
                      </FormControl>
                    ))}
                  </Grid>
                </Box>

                <Box>
                  <Heading size="sm" mb={3}>
                    Draft reply
                  </Heading>
                  <VStack align="stretch" spacing={3}>
                    <FormControl>
                      <FormLabel fontSize="xs">Subject</FormLabel>
                      <Input
                        size="sm"
                        value={draftSubject}
                        onChange={(e) => setDraftSubject(e.target.value)}
                      />
                    </FormControl>
                    <FormControl>
                      <FormLabel fontSize="xs">Body</FormLabel>
                      <Textarea
                        rows={10}
                        value={draftBody}
                        onChange={(e) => setDraftBody(e.target.value)}
                      />
                    </FormControl>
                  </VStack>
                </Box>

                {analysis?.model && (
                  <Text fontSize="xs" color="gray.500">
                    Model: {analysis.model} · prompt v{analysis.prompt_version} ·{" "}
                    {analysis.input_tokens}+{analysis.output_tokens} tokens · $
                    {analysis.cost_usd?.toFixed(5)} · {analysis.latency_ms}ms
                  </Text>
                )}
              </VStack>
            )}
          </ModalBody>
          <ModalFooter gap={2}>
            <Button
              variant="outline"
              onClick={() => enquiry && reanalyseMutation.mutate()}
              isLoading={reanalyseMutation.isPending}
              isDisabled={!enquiry}
            >
              Re-analyse
            </Button>
            <Button
              variant="outline"
              onClick={() => saveMutation.mutate()}
              isLoading={saveMutation.isPending}
              isDisabled={isPending || analysis?.status === "sent"}
            >
              Save edits
            </Button>
            <Button
              variant="primary"
              onClick={() => setConfirmSendOpen(true)}
              isDisabled={!canSend || respondMutation.isPending}
            >
              Send reply
            </Button>
          </ModalFooter>
        </ModalContent>
      </Modal>

      <AlertDialog
        isOpen={confirmSendOpen}
        leastDestructiveRef={cancelRef}
        onClose={() => setConfirmSendOpen(false)}
      >
        <AlertDialogOverlay>
          <AlertDialogContent>
            <AlertDialogHeader>Send reply?</AlertDialogHeader>
            <AlertDialogBody>
              This will email the draft reply to {enquiry?.email}. This cannot be
              undone.
            </AlertDialogBody>
            <AlertDialogFooter gap={2}>
              <Button ref={cancelRef} onClick={() => setConfirmSendOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="primary"
                onClick={() => respondMutation.mutate()}
                isLoading={respondMutation.isPending}
              >
                Send
              </Button>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialogOverlay>
      </AlertDialog>
    </>
  )
}

export default function EnquiriesSection() {
  const [selected, setSelected] = useState<EnquiryAdminPublic | null>(null)

  const { data, isPending } = useQuery({
    queryKey: ["enquiries"],
    queryFn: () =>
      enquiriesReadEnquiries({ query: { skip: 0, limit: 50 }, throwOnError: true }),
  })

  return (
    <Box mt={8}>
      <Heading size="md" mb={4}>
        Enquiries
      </Heading>
      <TableContainer>
        <Table size={{ base: "sm", md: "md" }}>
          <Thead>
            <Tr>
              <Th>Received</Th>
              <Th>From</Th>
              <Th>Subject</Th>
              <Th>Status</Th>
              <Th>Analysis</Th>
              <Th />
            </Tr>
          </Thead>
          <Tbody>
            {isPending ? (
              <Tr>
                <Td colSpan={6}>
                  <Skeleton height="40px" />
                </Td>
              </Tr>
            ) : data?.data.length ? (
              data.data.map((enquiry) => (
                <Tr key={enquiry.id}>
                  <Td whiteSpace="nowrap">
                    {new Date(enquiry.created_at).toLocaleString()}
                  </Td>
                  <Td>
                    {enquiry.name}
                    <Text fontSize="xs" color="gray.500">
                      {enquiry.email}
                    </Text>
                  </Td>
                  <Td maxW="200px" isTruncated>
                    {enquiry.subject || "—"}
                  </Td>
                  <Td>
                    <Badge colorScheme={enquiry.status === "responded" ? "green" : "gray"}>
                      {enquiry.status}
                    </Badge>
                  </Td>
                  <Td>
                    <HStack spacing={1}>
                      <AnalysisStatusBadge status={enquiry.analysis_status} />
                      {!!enquiry.missing_information_count && (
                        <Badge colorScheme="orange">
                          {enquiry.missing_information_count}
                        </Badge>
                      )}
                    </HStack>
                  </Td>
                  <Td>
                    <Button size="sm" variant="outline" onClick={() => setSelected(enquiry)}>
                      Review
                    </Button>
                  </Td>
                </Tr>
              ))
            ) : (
              <Tr>
                <Td colSpan={6}>
                  <Text color="gray.500">No enquiries yet.</Text>
                </Td>
              </Tr>
            )}
          </Tbody>
        </Table>
      </TableContainer>
      <EnquiryReviewModal enquiry={selected} onClose={() => setSelected(null)} />
    </Box>
  )
}
