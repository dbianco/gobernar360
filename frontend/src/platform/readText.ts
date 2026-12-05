/** The file's text: UTF-8, or Windows-1252 as older Excel versions save it. */
export function readText(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(reader.error)
    reader.onload = () => {
      const bytes = reader.result as ArrayBuffer
      try {
        resolve(new TextDecoder('utf-8', { fatal: true }).decode(bytes))
      } catch {
        resolve(new TextDecoder('windows-1252').decode(bytes))
      }
    }
    reader.readAsArrayBuffer(file)
  })
}
