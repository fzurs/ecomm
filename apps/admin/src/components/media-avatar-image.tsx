"use client"
import { AvatarImage } from "@workspace/ui/components/avatar"
import type * as React from "react"

/** The side of the API's thumbnails, in px (THUMBNAIL_SIZE in apps/api/store/images.py). */
const THUMBNAIL_SIZE = 128

/**
 * An `AvatarImage` of Django's media (a product's or a customer's image) at
 * the size it shows, in px: the API's thumbnail (`image_thumbnail`, square,
 * cropped to the centre) when it's enough at 2x, the original (800×800 for a
 * product) otherwise or if there's no thumbnail.
 */
export function MediaAvatarImage({
  src,
  thumbnail,
  size,
  ...props
}: Omit<React.ComponentProps<typeof AvatarImage>, "src" | "srcSet"> & {
  src: string
  thumbnail?: string | null
  size: number
}) {
  const small = thumbnail && size * 2 <= THUMBNAIL_SIZE
  return <AvatarImage src={small ? thumbnail : src} {...props} />
}
