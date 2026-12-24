export interface Filter {
  startDate: Date | null;
  endDate: Date | null;
  status?: "active" | "inactive" | "archived";
}
