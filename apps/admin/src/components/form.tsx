import { useFieldContext, useFormContext } from "@/hooks/form-context"
import { Alert, AlertDescription } from "@workspace/ui/components/alert"
import { Button } from "@workspace/ui/components/button"
import { Checkbox } from "@workspace/ui/components/checkbox"
import {
  Field,
  FieldContent,
  FieldDescription,
  FieldError,
  FieldLabel,
} from "@workspace/ui/components/field"
import { Input } from "@workspace/ui/components/input"
import {
  InputOTP,
  InputOTPGroup,
  InputOTPSlot,
} from "@workspace/ui/components/input-otp"
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupInput,
} from "@workspace/ui/components/input-group"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@workspace/ui/components/select"
import { Textarea } from "@workspace/ui/components/textarea"
import { CircleAlertIcon, EyeIcon, EyeOffIcon } from "lucide-react"
import * as React from "react"

export function Form({
  onSubmit,
  children,
  ...props
}: React.ComponentProps<"form">) {
  const form = useFormContext()

  return (
    <form
      {...props}
      id={form.formId}
      onSubmit={async (e) => {
        e.preventDefault()
        e.stopPropagation()
        onSubmit?.(e)
        const formElement = e.currentTarget
        try {
          await form.handleSubmit()
        } finally {
          scrollToFirstInvalidField(formElement)
        }
      }}
    >
      <FormError />
      {children}
    </form>
  )
}

/** The form-level error set by `applyServerErrors` (e.g. wrong credentials). */
function FormError() {
  const form = useFormContext()

  return (
    <form.Subscribe
      selector={(state) => state.errorMap.onSubmit}
      children={(error) => {
        // Schema errors also land here, as a map of field issues: those are
        // shown on each field, so only a `{ message }` error is rendered.
        const message =
          error && typeof error === "object" && "message" in error
            ? error.message
            : undefined
        if (typeof message !== "string") return null

        return (
          <Alert variant="destructive" data-slot="form-error" className="mb-6">
            <CircleAlertIcon />
            <AlertDescription>{message}</AlertDescription>
          </Alert>
        )
      }}
    />
  )
}

function scrollToFirstInvalidField(formElement: HTMLFormElement) {
  // Wait for React to render the field errors before measuring.
  requestAnimationFrame(() => {
    formElement
      .querySelector(
        '[data-slot="form-error"], [data-slot="field"][data-invalid="true"]'
      )
      ?.scrollIntoView({ block: "nearest", behavior: "smooth" })
  })
}

export function TextField({
  label,
  description,
  ...props
}: React.ComponentProps<typeof Input> & {
  label: string
  description?: string
}) {
  const field = useFieldContext()
  const fieldId = React.useId()

  const isInvalid = field.state.meta.isTouched && !field.state.meta.isValid

  return (
    <Field data-invalid={isInvalid}>
      <FieldLabel htmlFor={fieldId}>{label}</FieldLabel>
      <Input
        id={fieldId}
        name={field.name}
        value={(field.state.value as string) ?? ""}
        onBlur={field.handleBlur}
        onChange={(e) => field.handleChange(e.target.value)}
        aria-invalid={isInvalid}
        {...props}
      />
      {description && <FieldDescription>{description}</FieldDescription>}
      {isInvalid && <FieldError errors={field.state.meta.errors} />}
    </Field>
  )
}

export function NumberField({
  ...props
}: React.ComponentProps<typeof TextField>) {
  const field = useFieldContext()

  return (
    <TextField
      type="number"
      inputMode="decimal"
      onChange={(e) => {
        const raw = e.target.value
        const next = raw === "" ? null : e.target.valueAsNumber
        field.handleChange(Number.isNaN(next) ? null : next)
      }}
      {...props}
    />
  )
}

export function EmailField({
  label = "Email",
  ...props
}: Omit<React.ComponentProps<typeof TextField>, "label" | "type"> & {
  label?: string
}) {
  return (
    <TextField
      inputMode="email"
      autoComplete="email"
      type="email"
      label={label}
      {...props}
    />
  )
}

export function TextareaField({
  label,
  description,
  ...props
}: React.ComponentProps<typeof Textarea> & {
  label: string
  description?: string
}) {
  const field = useFieldContext()
  const fieldId = React.useId()

  const isInvalid = field.state.meta.isTouched && !field.state.meta.isValid

  return (
    <Field data-invalid={isInvalid}>
      <FieldLabel htmlFor={fieldId}>{label}</FieldLabel>
      <Textarea
        id={fieldId}
        name={field.name}
        value={(field.state.value as string) ?? ""}
        onBlur={field.handleBlur}
        onChange={(e) => field.handleChange(e.target.value)}
        aria-invalid={isInvalid}
        {...props}
      />
      {description && <FieldDescription>{description}</FieldDescription>}
      {isInvalid && <FieldError errors={field.state.meta.errors} />}
    </Field>
  )
}

export function InputGroupField({
  label,
  description,
  children,
  ...props
}: React.ComponentProps<typeof InputGroupInput> & {
  label: string
  description?: React.ReactNode
}) {
  const field = useFieldContext()
  const fieldId = React.useId()

  const isInvalid = field.state.meta.isTouched && !field.state.meta.isValid

  return (
    <Field data-invalid={isInvalid}>
      <FieldLabel htmlFor={fieldId}>{label}</FieldLabel>
      <InputGroup>
        <InputGroupInput
          id={fieldId}
          name={field.name}
          value={(field.state.value as string) ?? ""}
          onBlur={field.handleBlur}
          onChange={(e) => field.handleChange(e.target.value)}
          aria-invalid={isInvalid}
          {...props}
        />
        {children}
      </InputGroup>
      {description && <FieldDescription>{description}</FieldDescription>}
      {isInvalid && <FieldError errors={field.state.meta.errors} />}
    </Field>
  )
}

/**
 * A one-time code (2FA): one box per digit. `onComplete` runs once every box
 * is filled, e.g. to submit without a click.
 */
export function OtpField({
  label,
  description,
  length = 6,
  onComplete,
  disabled,
}: {
  label: string
  description?: React.ReactNode
  length?: number
  onComplete?: () => void
  disabled?: boolean
}) {
  const field = useFieldContext<string>()
  const fieldId = React.useId()
  const inputRef = React.useRef<HTMLInputElement>(null)

  const isInvalid = field.state.meta.isTouched && !field.state.meta.isValid

  // Disabling drops the focus: back on it when enabled again (e.g. after a
  // wrong code), so the next one can be typed right away.
  const wasDisabled = React.useRef(disabled)
  React.useEffect(() => {
    if (wasDisabled.current && !disabled) inputRef.current?.focus()
    wasDisabled.current = disabled
  }, [disabled])

  return (
    <Field data-invalid={isInvalid}>
      <FieldLabel htmlFor={fieldId} className="sr-only">
        {label}
      </FieldLabel>
      <InputOTP
        ref={inputRef}
        id={fieldId}
        name={field.name}
        maxLength={length}
        pattern={"^\\d+$"}
        inputMode="numeric"
        autoComplete="one-time-code"
        autoFocus
        value={field.state.value ?? ""}
        onChange={field.handleChange}
        onBlur={field.handleBlur}
        onComplete={onComplete}
        disabled={disabled}
        aria-invalid={isInvalid}
        containerClassName="justify-center"
      >
        <InputOTPGroup>
          {Array.from({ length }, (_, index) => (
            <InputOTPSlot
              key={index}
              index={index}
              aria-invalid={isInvalid}
              className="size-11 text-lg"
            />
          ))}
        </InputOTPGroup>
      </InputOTP>
      {description && (
        <FieldDescription className="text-center">
          {description}
        </FieldDescription>
      )}
      {isInvalid && (
        <FieldError className="text-center" errors={field.state.meta.errors} />
      )}
    </Field>
  )
}

export function PasswordField({
  label = "Password",
  ...props
}: Omit<
  React.ComponentProps<typeof InputGroupField>,
  "label" | "type" | "children"
> & {
  label?: string
}) {
  const [visible, setVisible] = React.useState(false)

  return (
    <InputGroupField
      autoComplete="current-password"
      type={visible ? "text" : "password"}
      label={label}
      {...props}
    >
      <InputGroupAddon align="inline-end">
        <InputGroupButton
          type="button"
          size="icon-xs"
          aria-label={visible ? "Hide password" : "Show password"}
          aria-pressed={visible}
          onClick={() => setVisible((v) => !v)}
        >
          {visible ? <EyeOffIcon /> : <EyeIcon />}
        </InputGroupButton>
      </InputGroupAddon>
    </InputGroupField>
  )
}

export function CheckboxField({
  label,
  ...props
}: React.ComponentProps<typeof Checkbox> & {
  label: string
}) {
  const field = useFieldContext()
  const fieldId = React.useId()

  const isInvalid = field.state.meta.isTouched && !field.state.meta.isValid

  return (
    <Field data-invalid={isInvalid} orientation="horizontal">
      <Checkbox
        id={fieldId}
        name={field.name}
        aria-invalid={isInvalid}
        checked={field.state.value as boolean}
        onBlur={field.handleBlur}
        onCheckedChange={(checked) => field.handleChange(checked === true)}
        {...props}
      />
      <FieldLabel htmlFor={fieldId}>{label}</FieldLabel>
    </Field>
  )
}

export function FileField({
  label,
  description,
  ...props
}: React.ComponentProps<typeof Input> & {
  // Optional: without one, pass an aria-label (e.g. inside a group of fields
  // that shares a label).
  label?: string
  description?: string
}) {
  const field = useFieldContext()
  const fieldId = React.useId()

  const isInvalid = field.state.meta.isTouched && !field.state.meta.isValid

  return (
    <Field data-invalid={isInvalid}>
      {label && <FieldLabel htmlFor={fieldId}>{label}</FieldLabel>}
      <Input
        type="file"
        id={fieldId}
        name={field.name}
        // value={(field.state.value as string) ?? ""}
        onBlur={field.handleBlur}
        onChange={(e) => field.handleChange(e.target.files?.item(0) ?? null)}
        aria-invalid={isInvalid}
        {...props}
      />
      {description && <FieldDescription>{description}</FieldDescription>}
      {isInvalid && <FieldError errors={field.state.meta.errors} />}
    </Field>
  )
}

// The icon (e.g. a status dot) centered on the label: the select's item text
// and value don't center their children vertically.
function OptionLabel({
  option,
}: {
  option: { label: string; icon?: React.JSX.Element }
}) {
  return (
    <span className="flex items-center gap-2">
      {option.icon}
      {option.label}
    </span>
  )
}

export function SelectField({
  label,
  description,
  options,
  placeholder,
  orientation = "vertical",
  ...props
}: React.ComponentProps<typeof SelectTrigger> & {
  label: string
  description?: string
  // Horizontal: the label and description beside the select, not above.
  orientation?: "vertical" | "horizontal"
  // Numbers too: the field keeps the option value as is (e.g. an ARCA code).
  options: {
    label: string
    value: string | number
    icon?: React.JSX.Element
  }[]
  placeholder?: string
}) {
  const field = useFieldContext()
  const fieldId = React.useId()

  const isInvalid = field.state.meta.isTouched && !field.state.meta.isValid

  const select = (
    <Select<string | number>
      name={field.name}
      items={options}
      value={field.state.value as string | number}
      onValueChange={field.handleChange}
    >
      <SelectTrigger
        id={fieldId}
        aria-invalid={isInvalid}
        className="w-full"
        {...props}
      >
        <SelectValue>
          {(value) => {
            // The icon is shown next to the selected label, as in the list.
            const option = options.find((opt) => opt.value === value)
            if (!option) return placeholder
            return <OptionLabel option={option} />
          }}
        </SelectValue>
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          {options.map((opt) => (
            <SelectItem key={String(opt.value)} value={opt.value}>
              <OptionLabel option={opt} />
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  )

  if (orientation === "horizontal") {
    return (
      // With a FieldContent, a horizontal Field aligns its children to the top
      // (meant for checkboxes): the select is centered on the label instead.
      <Field
        data-invalid={isInvalid}
        orientation="horizontal"
        className="has-[>[data-slot=field-content]]:items-center"
      >
        <FieldContent>
          <FieldLabel htmlFor={fieldId}>{label}</FieldLabel>
          {description && <FieldDescription>{description}</FieldDescription>}
          {isInvalid && <FieldError errors={field.state.meta.errors} />}
        </FieldContent>
        {select}
      </Field>
    )
  }

  return (
    <Field data-invalid={isInvalid}>
      <FieldLabel htmlFor={fieldId}>{label}</FieldLabel>
      {select}
      {description && <FieldDescription>{description}</FieldDescription>}
      {isInvalid && <FieldError errors={field.state.meta.errors} />}
    </Field>
  )
}

export function SubmitButton({
  ...props
}: React.ComponentProps<typeof Button>) {
  const form = useFormContext()

  return (
    <form.Subscribe
      selector={(state) => [state.isSubmitting, state.isPristine]}
      children={([isSubmitting, isPristine]) => (
        <Button
          form={form.formId}
          type="submit"
          disabled={isSubmitting || isPristine}
          {...props}
        />
      )}
    />
  )
}
