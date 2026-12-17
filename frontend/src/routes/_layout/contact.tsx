import {
  Alert,
  AlertDescription,
  AlertIcon,
  Box,
  Button,
  Container,
  FormControl,
  FormErrorMessage,
  FormLabel,
  Heading,
  Icon,
  Input,
  Link,
  Stack,
  Text,
  Textarea,
  VStack,
} from "@chakra-ui/react"
import { useMutation } from "@tanstack/react-query"
import {
  Link as RouterLink,
  createFileRoute,
  useSearch,
} from "@tanstack/react-router"
import { useEffect, useRef, useState } from "react"
import { type SubmitHandler, useForm } from "react-hook-form"
import {
  FaCloud,
  FaEnvelope,
  FaLinkedin,
  FaMastodon,
  FaReddit,
  FaWhatsapp,
} from "react-icons/fa"

import { type ContactEnquiryCreate, enquiriesSubmitEnquiry } from "../../client"
import { readEnquiry } from "../../components/Items/colourPicker"
import useCustomToast from "../../hooks/useCustomToast"
import { emailPattern } from "../../utils"

export const Route = createFileRoute("/_layout/contact")({
  component: Contact,
  validateSearch: (search) => ({
    subject:
      typeof search.subject === "string" ? search.subject.slice(0, 255) : "",
    message:
      typeof search.message === "string"
        ? search.message.slice(0, 5000)
        : undefined,
    draft:
      typeof search.draft === "string" ? search.draft.slice(0, 36) : undefined,
  }),
})

function Contact() {
  const search = useSearch({ from: Route.id })
  const {
    subject = "",
    message: queryMessage,
    draft,
  } = search as {
    subject?: string
    message?: string
    draft?: string
  }
  const handoff = draft ? readEnquiry(draft) : {}
  const message = handoff.message ?? queryMessage
  const {
    register,
    handleSubmit,
    reset,
    resetField,
    formState: { errors, dirtyFields },
  } = useForm<ContactEnquiryCreate>({ defaultValues: { subject, message } })
  const lastPrefill = useRef(JSON.stringify([subject, message]))
  const [pendingPrefill, setPendingPrefill] = useState<{
    subject: string
    message?: string
  } | null>(null)
  useEffect(() => {
    const signature = JSON.stringify([subject, message])
    if (lastPrefill.current === signature) return
    lastPrefill.current = signature
    if (dirtyFields.subject || dirtyFields.message) {
      setPendingPrefill({ subject, message })
    } else {
      resetField("subject", { defaultValue: subject })
      resetField("message", { defaultValue: message ?? "" })
      setPendingPrefill(null)
    }
  }, [subject, message, dirtyFields.subject, dirtyFields.message, resetField])
  const showToast = useCustomToast()

  const mutation = useMutation({
    mutationFn: (data: ContactEnquiryCreate) =>
      enquiriesSubmitEnquiry({ body: data, throwOnError: true }),
    onSuccess: () => {
      showToast(
        "Message sent.",
        "Thank you for your enquiry. We'll get back to you soon.",
        "success",
      )
      reset()
    },
  })

  const onSubmit: SubmitHandler<ContactEnquiryCreate> = (data) => {
    if (handoff.error) return
    mutation.mutate(data)
  }

  const socialLinks = [
    {
      name: "Mastodon",
      url: import.meta.env.VITE_MASTODON_URL,
      icon: FaMastodon,
      color: "#6364FF",
    },
    {
      name: "Bluesky",
      url: import.meta.env.VITE_BLUESKY_URL,
      icon: FaCloud,
      color: "#1185FE",
    },
    {
      name: "Reddit",
      url: import.meta.env.VITE_REDDIT_URL,
      icon: FaReddit,
      color: "#FF4500",
    },
    {
      name: "LinkedIn",
      url: import.meta.env.VITE_LINKEDIN_URL,
      icon: FaLinkedin,
      color: "#0A66C2",
    },
  ].filter((l) => l.url)

  return (
    <Container maxW="4xl" py={8}>
      <VStack spacing={6} align="flex-start">
        <Heading size="lg">Contact</Heading>
        <Text>
          Questions or feedback? Email us, chat on WhatsApp, or send us a
          message using the form below.
        </Text>
        <Stack
          direction={{ base: "column", sm: "row" }}
          spacing={3}
          w="100%"
          maxW="xl"
        >
          <Button
            as="a"
            href="mailto:karl@ubdm.io"
            variant="primary"
            leftIcon={<FaEnvelope aria-hidden="true" />}
            minH="44px"
          >
            karl@ubdm.io
          </Button>
          <Button
            as="a"
            href="https://wa.me/4915258521897"
            target="_blank"
            rel="noopener noreferrer"
            bg="green.700"
            color="white"
            _hover={{ bg: "green.800" }}
            _active={{ bg: "green.900" }}
            leftIcon={<FaWhatsapp aria-hidden="true" />}
            minH="44px"
          >
            Chat on WhatsApp
          </Button>
        </Stack>

        <Box as="form" onSubmit={handleSubmit(onSubmit)} w="100%" maxW="xl">
          <VStack spacing={4} align="stretch">
            {handoff.error && (
              <Alert status="error">
                <AlertIcon />
                {handoff.error}
              </Alert>
            )}
            {pendingPrefill && (
              <Alert status="info">
                <AlertIcon />
                <Box>
                  <Text mb={2}>
                    You opened another enquiry. Keep your draft or use the new
                    product and colour details.
                  </Text>
                  <Button
                    size="sm"
                    mr={2}
                    onClick={() => {
                      resetField("subject", {
                        defaultValue: pendingPrefill.subject,
                      })
                      resetField("message", {
                        defaultValue: pendingPrefill.message ?? "",
                      })
                      setPendingPrefill(null)
                    }}
                  >
                    Use new details
                  </Button>
                  <Button size="sm" onClick={() => setPendingPrefill(null)}>
                    Keep my draft
                  </Button>
                </Box>
              </Alert>
            )}
            <FormControl isInvalid={!!errors.name} isRequired>
              <FormLabel htmlFor="name">Name</FormLabel>
              <Input
                id="name"
                {...register("name", { required: "Name is required" })}
                placeholder="Your name"
                maxLength={255}
              />
              {errors.name && (
                <FormErrorMessage>{errors.name.message}</FormErrorMessage>
              )}
            </FormControl>
            <FormControl isInvalid={!!errors.email} isRequired>
              <FormLabel htmlFor="email">Email</FormLabel>
              <Input
                id="email"
                {...register("email", {
                  required: "Email is required",
                  pattern: emailPattern,
                })}
                placeholder="you@example.com"
                type="email"
              />
              {errors.email && (
                <FormErrorMessage>{errors.email.message}</FormErrorMessage>
              )}
            </FormControl>
            <FormControl isInvalid={!!errors.subject}>
              <FormLabel htmlFor="subject">Subject (optional)</FormLabel>
              <Input
                id="subject"
                {...register("subject")}
                placeholder="What is this about?"
                maxLength={255}
              />
              {errors.subject && (
                <FormErrorMessage>{errors.subject.message}</FormErrorMessage>
              )}
            </FormControl>
            <FormControl isInvalid={!!errors.message} isRequired>
              <FormLabel htmlFor="message">Message</FormLabel>
              <Textarea
                id="message"
                {...register("message", { required: "Message is required" })}
                placeholder="How can we help?"
                rows={6}
                maxLength={5000}
              />
              {errors.message && (
                <FormErrorMessage>{errors.message.message}</FormErrorMessage>
              )}
            </FormControl>
            {/* Honeypot: hidden from real users, bots fill it in */}
            <Input
              {...register("website")}
              type="text"
              tabIndex={-1}
              autoComplete="off"
              aria-hidden="true"
              position="absolute"
              left="-9999px"
              height={0}
              width={0}
              opacity={0}
            />
            {mutation.isError && (
              <Alert status="error" role="alert" borderRadius="md">
                <AlertIcon />
                <AlertDescription>
                  Sorry, we couldn't send your message. Please try again later,
                  or email us directly at{" "}
                  <Link href="mailto:karl@ubdm.io" textDecoration="underline">
                    karl@ubdm.io
                  </Link>
                  . Your message is still in the form.
                </AlertDescription>
              </Alert>
            )}
            <Button
              variant="primary"
              type="submit"
              isLoading={mutation.isPending}
              isDisabled={!!handoff.error}
              loadingText="Sending…"
              alignSelf="flex-start"
              w={{ base: "100%", sm: "auto" }}
              minH="44px"
            >
              Send message
            </Button>
            <Text
              role="status"
              aria-live="polite"
              aria-atomic="true"
              fontSize="sm"
            >
              {mutation.isPending &&
                "Sending your message… This may take a few seconds. Please keep this page open."}
            </Text>
            <Text fontSize="sm" color="gray.500">
              By submitting this form you agree that we use your details to
              respond to your enquiry. See our{" "}
              <Link as={RouterLink} to="/privacy" color="ui.main">
                privacy policy
              </Link>
              .
            </Text>
          </VStack>
        </Box>

        {socialLinks.length > 0 && (
          <Box>
            <Heading size="md" mb={3}>
              Follow us
            </Heading>
            <VStack spacing={2} align="flex-start">
              {socialLinks.map(({ name, url, icon, color }) => (
                <Link key={url} href={url} isExternal color="ui.main">
                  <Icon as={icon} color={color} mr={2} />
                  {name}
                </Link>
              ))}
            </VStack>
          </Box>
        )}
      </VStack>
    </Container>
  )
}
