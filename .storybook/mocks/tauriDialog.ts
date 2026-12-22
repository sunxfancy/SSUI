export async function open(options?: { directory?: boolean; multiple?: boolean }): Promise<string | string[] | null> {
  if (options?.directory) {
    return 'C:/Users/demo/Documents/Projects';
  }
  return null;
}

export async function save(options?: { defaultPath?: string }): Promise<string | null> {
  return options?.defaultPath ? '/mock/' + options.defaultPath : null;
}
