import { expect, test } from '@playwright/test'

const adminUser={id:'admin-test-id',name:'Gift Admin',email:'admin@example.test',role:'SUPER_ADMIN'}
const product={id:'product-test-id',name:'Test gift',slug:'test-gift',sku:'TEST-1',short_description:'',description:'',price:100,compare_at_price:null,category_id:null,occasion_ids:[],images:[],image_url:null,customization_options:[],stock_quantity:1,made_to_order:false,preparation_days:2,is_customizable:false,is_featured:false,allow_gift_message:false,allow_customer_photo_upload:false,gift_wrapping_available:false,is_published:false,created_at:'2026-01-01T00:00:00Z'}
const order={id:'order-test-id',order_number:'GS-E2E-1',status:'PLACED',payment_status:'COD_PENDING',payment_method:'COD',subtotal:100,delivery_fee:0,total:100,created_at:'2026-01-01T00:00:00Z',customer:{name:'Customer Test',email:'customer@example.test',phone:'1234567890'},address:null,items:[],payment:null,history:[],delivery_assignment:null}
const customer={id:'customer-test-id',name:'Customer Test',email:'customer@example.test',phone:'1234567890',is_active:true,is_verified:true,marketing_consent:false,created_at:'2026-01-01T00:00:00Z',order_count:0,purchase_total:0,orders:[]}

test('every Superadmin route renders its own page on direct URL access and refresh',async({page})=>{
 await page.route('**/auth/refresh',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({access_token:'isolated-test-token',user:adminUser})}))
 await page.route('**/api/v1/admin/**',route=>{
  const path=new URL(route.request().url()).pathname
  let body:any=[]
  if(path.endsWith('/dashboard'))body={revenue_total:0,revenue_today:0,orders_total:0,orders_by_status:{},active_products:0,customers_total:0,pending_payment_verification:0,low_stock_products:0,custom_requests_pending:0,wishlist_events:0,cart_items:0,sales_trend:[],recent_orders:[],popular_products:[]}
  else if(path.endsWith('/products/product-test-id'))body=product
  else if(path.endsWith('/products'))body={items:[],total:0,page:1,page_size:20}
  else if(path.endsWith('/orders/order-test-id'))body=order
  else if(path.endsWith('/orders'))body={items:[],total:0,page:1,page_size:20}
  else if(path.endsWith('/customers/customer-test-id'))body=customer
  else if(path.endsWith('/customers'))body={items:[],total:0,page:1,page_size:25}
  else if(path.endsWith('/reports'))body={monthly_sales:[],payment_methods:[]}
  else if(path.endsWith('/profile'))body=adminUser
  else if(path.endsWith('/settings'))body={}
  return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body)})
 })

 const pages:[string,string][]=[
  ['/admin','Overview'],['/admin/products','Products'],['/admin/products/new','Create a product'],['/admin/products/product-test-id/edit','Edit product'],
  ['/admin/categories','Categories'],['/admin/occasions','Occasions'],['/admin/orders','Orders'],['/admin/orders/order-test-id','GS-E2E-1'],
  ['/admin/payments','Payments'],['/admin/customers','Customers'],['/admin/customers/customer-test-id','Customer Test'],
  ['/admin/customer-interest/wishlist','Wishlist interest'],['/admin/customer-interest/carts','Cart interest'],['/admin/custom-requests','Custom gift requests'],
  ['/admin/delivery','Delivery'],['/admin/banners','Banners'],['/admin/reports','Reports'],['/admin/notifications','Notifications'],
  ['/admin/settings','Business settings'],['/admin/profile','My profile'],['/admin/audit-logs','Audit logs'],['/admin/change-password','Change password'],
 ]
 for(const [url,heading] of pages){
  await page.goto(url)
  await expect(page.getByRole('heading',{name:heading,exact:true})).toBeVisible()
  await expect(page.locator('.admin-sidebar')).toBeVisible()
  await expect(page.locator('.topbar,.footer,.bottom-nav')).toHaveCount(0)
  expect(await page.locator('.admin-nav-link.active').count()).toBeLessThanOrEqual(1)
  await page.reload()
  await expect(page.getByRole('heading',{name:heading,exact:true})).toBeVisible()
 }

 await page.goto('/admin/not-a-real-page')
 await expect(page.getByRole('heading',{name:'This workspace page does not exist.'})).toBeVisible()
})

test('customer accounts see the unauthorized workspace message',async({page})=>{
 await page.route('**/auth/refresh',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({access_token:'isolated-customer-token',user:{...adminUser,role:'CUSTOMER'}})}))
 await page.goto('/admin')
 await expect(page.getByRole('heading',{name:'Superadmin access required'})).toBeVisible()
 await expect(page.locator('.admin-sidebar')).toHaveCount(0)
})
