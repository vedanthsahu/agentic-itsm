/** The address people open in the browser. Read when needed, because the .env file is loaded after this module. */
export const appUrl = () => process.env.APP_URL || 'http://localhost:4200';
