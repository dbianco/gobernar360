/** Longest side, in pixels: the API keeps no more than this. */
const MAX_SIDE = 1600
const QUALITY = 0.8

/**
 * A photo as small as it will be kept, so that it does not take minutes (and the data of the
 * phone) to send. Drawing it again also leaves behind what the phone wrote in it, such as where
 * it was taken. Whatever this browser cannot open is sent as it is: the API decides.
 */
export async function shrinkPhoto(file: Blob): Promise<Blob> {
  try {
    const image = await createImageBitmap(file)
    const scale = Math.min(1, MAX_SIDE / Math.max(image.width, image.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(image.width * scale)
    canvas.height = Math.round(image.height * scale)
    canvas.getContext('2d')!.drawImage(image, 0, 0, canvas.width, canvas.height)
    image.close()
    return await new Promise<Blob>((resolve) =>
      canvas.toBlob((made) => resolve(made ?? file), 'image/jpeg', QUALITY),
    )
  } catch {
    return file
  }
}
