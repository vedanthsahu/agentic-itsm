/** Copies only the named fields that have a value. The server refuses fields that it does not know. */
export function pickFields(data: any, fields: string[]): Record<string, any> {
  return Object.fromEntries(
    fields.filter((field) => data?.[field] !== undefined).map((field) => [field, data[field]])
  );
}
