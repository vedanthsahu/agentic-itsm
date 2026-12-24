import { ToastrService } from 'ngx-toastr';

export function showToastrMessage(
  toastrService: ToastrService,
  message: string,
  type: 'success' | 'info' | 'warning' | 'error' = 'success'
) {
  console.log('show otoastr');

  if (type === 'error') {
    toastrService.error(message);
  } else if (type === 'info') {
    toastrService.info(message);
  } else if (type === 'warning') {
    toastrService.warning(message);
  } else {
    toastrService.success(message);
  }
}
