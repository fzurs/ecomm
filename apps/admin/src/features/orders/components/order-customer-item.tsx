import { CustomerSummary } from "@workspace/api-client"
import {
  Item,
  ItemActions,
  ItemContent,
  ItemDescription,
  ItemMedia,
  ItemTitle,
} from "@workspace/ui/components/item"
import { Avatar, AvatarFallback } from "@workspace/ui/components/avatar"
import { buttonVariants } from "@workspace/ui/components/button"
import { EyeIcon, MailIcon } from "lucide-react"
import { Link } from "@tanstack/react-router"
import { MediaAvatarImage } from "@/components/media-avatar-image"

export function OrderCustomerItem({ customer }: { customer: CustomerSummary }) {
  return (
    <Item variant="muted">
      <ItemMedia variant="image">
        <Avatar size="lg">
          {customer.image && (
            <MediaAvatarImage
              src={customer.image}
              thumbnail={customer.image_thumbnail}
              size={40}
            />
          )}
          <AvatarFallback />
        </Avatar>
      </ItemMedia>
      <ItemContent className="min-w-0">
        <ItemTitle>{customer.name}</ItemTitle>
        {customer.email && (
          <ItemDescription className="flex items-center gap-2">
            <MailIcon className="size-4 shrink-0" />
            <span className="truncate">{customer.email}</span>
          </ItemDescription>
        )}
      </ItemContent>
      <ItemActions>
        <Link
          to="/customers/$id"
          params={{ id: String(customer.id) }}
          className={buttonVariants({ variant: "ghost" })}
        >
          <EyeIcon />
          <span>View details</span>
        </Link>
      </ItemActions>
    </Item>
  )
}
