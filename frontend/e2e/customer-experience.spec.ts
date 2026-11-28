import { expect, test } from '@playwright/test'

const customer={id:'customer-e2e',name:'Mina Test',email:'mina@example.test',role:'CUSTOMER'}
const product={id:'10000000-0000-4000-8000-000000000001',name:'Tiny flower gift',slug:'tiny-flower-gift',description:'A handmade gift',price:420,image_url:null,category:'Birthday',is_customizable:true,preparation_days:3}

test('wishlist state syncs across storefront, details, wishlist and refresh',async({page})=>{
 let saved=false
 await page.route('**/api/v1/**',async route=>{
  const url=new URL(route.request().url()),path=url.pathname.replace('/api/v1',''),method=route.request().method()
  if(path==='/auth/refresh')return route.fulfill({json:{access_token:'customer-token',user:customer}})
  if(path==='/cart')return route.fulfill({json:{items:[],total:0}})
  if(path==='/products'||path.startsWith('/products?'))return route.fulfill({json:[product]})
  if(path==='/products/tiny-flower-gift')return route.fulfill({json:product})
  if(path==='/wishlist'&&method==='GET')return route.fulfill({json:saved?[product]:[]})
  if(path==='/wishlist/10000000-0000-4000-8000-000000000001'&&method==='POST'){saved=true;return route.fulfill({json:{liked:true}})}
  if(path==='/wishlist/10000000-0000-4000-8000-000000000001'&&method==='DELETE'){saved=false;return route.fulfill({json:{liked:false}})}
  return route.fulfill({json:[]})
 })
 await page.goto('/gifts')
 const add=page.getByRole('button',{name:'Add Tiny flower gift to wishlist'})
 await expect(add).toBeVisible();await add.click();await expect(page.locator('.product-card-heart')).toHaveAttribute('aria-pressed','true')
 await expect(page.locator('.wishlist-head .count')).toHaveText('1')
 await page.getByRole('link',{name:/Tiny flower gift/}).click()
 const detailHeart=page.getByRole('button',{name:'Remove Tiny flower gift from wishlist'})
 await expect(detailHeart).toHaveAttribute('aria-pressed','true')
 await page.goto('/wishlist');await expect(page.getByRole('heading',{name:'Your wishlist.'})).toBeVisible()
 const remove=page.getByRole('button',{name:'Remove Tiny flower gift from wishlist'})
 await expect(remove).toBeVisible();await page.reload();await expect(page.getByRole('button',{name:'Remove Tiny flower gift from wishlist'})).toBeVisible()
 await page.getByRole('button',{name:'Remove Tiny flower gift from wishlist'}).click()
 await expect(page.getByText('Your wishlist is waiting')).toBeVisible()
 await expect(page.locator('.wishlist-head .count')).toHaveCount(0)
})

test('registration OTP success establishes a customer session and rejects an invalid OTP first',async({page})=>{
 let verified=false
 await page.route('**/api/v1/**',async route=>{
  const path=new URL(route.request().url()).pathname.replace('/api/v1','')
  if(path==='/auth/refresh')return route.fulfill({status:401,json:{detail:'No active session'}})
  if(path==='/auth/register')return route.fulfill({status:201,json:{message:'If eligible'}})
  if(path==='/auth/verify-email'){
   const body=route.request().postDataJSON()
   if(body.code!=='123456')return route.fulfill({status:400,json:{detail:'Invalid or expired verification code'}})
   verified=true;return route.fulfill({json:{access_token:'verified-customer-token',user:customer,message:'Your email has been verified successfully!'}})
  }
  if(path==='/cart')return route.fulfill({json:{items:[],total:0}})
  if(path==='/wishlist')return route.fulfill({json:[]})
  return route.fulfill({json:[]})
 })
 await page.goto('/register')
 await page.getByLabel('Your name').fill('Mina Test')
 await page.getByLabel('Email address').fill('mina@example.test')
 await page.locator('.password-control input').first().fill('GiftStudio!2026')
 await page.getByLabel(/I accept the/).check()
 await page.getByRole('button',{name:'Create my account'}).click()
 await expect(page).toHaveURL(/\/verify-email$/)
 await page.getByLabel('Email address').fill('mina@example.test')
 await page.getByLabel('Six digit code').fill('000000')
 await page.getByRole('button',{name:'Verify email'}).click()
 await expect(page.getByText('Invalid or expired verification code')).toBeVisible()
 await page.getByLabel('Six digit code').fill('123456')
 await page.getByRole('button',{name:'Verify email'}).click()
 await expect.poll(()=>verified).toBe(true)
 await expect(page).toHaveURL('/')
 await expect(page.getByRole('link',{name:/Mina/})).toBeVisible()
})

test('checkout price summary and order confirmation use returned order data without placing twice on refresh',async({page})=>{
 let checkoutCalls=0
 const order={id:'order-1',order_number:'GS-CHECK-1',status:'PLACED',payment_status:'COD_PENDING',payment_method:'COD',subtotal:420,delivery_fee:35,total:455,discount:0,created_at:'2026-11-28T09:00:00Z',estimated_delivery_start:null,estimated_delivery_end:null,preparation_days:3,items:[{id:'line-1',name:product.name,quantity:1,unit_price:420,preparation_days:3,customization:{gift_note:'Happy day'},image_url:null}],address:{label:'Home',recipient_name:'Mina Test',phone:'9876543210',line1:'12 Green Street',house_number:'12',street_address:'Green Street',locality:'Camp',city:'Pune',district:'Pune',state:'Maharashtra',postal_code:'411001'},history:[{status:'PLACED',note:'Order placed',created_at:'2026-11-28T09:00:00Z'}],delivery_assignment:null,payment:{method:'COD',status:'COD_PENDING'}}
 await page.route('**/api/v1/**',async route=>{
  const url=new URL(route.request().url()),path=url.pathname.replace('/api/v1',''),method=route.request().method()
  if(path==='/auth/refresh')return route.fulfill({json:{access_token:'customer-token',user:customer}})
  if(path==='/cart')return route.fulfill({json:{items:[{id:'cart-1',product,quantity:1,line_total:420}],total:420}})
  if(path==='/settings/public')return route.fulfill({json:{enable_cod:true,enable_upi:false,business:{delivery_fee:'35'}}})
  if(path==='/addresses')return route.fulfill({json:[]})
  if(path==='/delivery-serviceability/411001')return route.fulfill({json:{pincode:'411001',serviceable:true,delivery_fee:null,message:'Serviceability will be confirmed when the shop prepares your order.'}})
  if(path==='/locations/pincode/411001')return route.fulfill({json:{pincode:'411001',state:'Maharashtra',districts:['Pune'],post_offices:[{name:'Camp',district:'Pune'}]}})
  if(path==='/checkout'&&method==='POST'){checkoutCalls++;return route.fulfill({status:201,json:{id:order.id,order_number:order.order_number,status:'PLACED',payment_status:'COD_PENDING',total:455}})}
  if(path==='/orders/order-1')return route.fulfill({json:order})
  if(path==='/wishlist')return route.fulfill({json:[]})
  return route.fulfill({json:[]})
 })
 await page.goto('/checkout')
 for(const width of [320,350,375,390,430,768,1024,1440]){await page.setViewportSize({width,height:850});expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)}
 await page.getByLabel('Recipient full name').fill('Mina Test')
 await page.getByLabel('Mobile number').fill('9876543210')
 await page.getByLabel('PIN code').fill('411001')
 await page.getByLabel('State / Union Territory').fill('Maharashtra')
 await page.getByLabel('District').fill('Pune')
 await page.getByLabel('City / town').fill('Pune')
 await page.getByLabel('Locality / post office').fill('Camp')
 await page.getByLabel('House / flat number').fill('12')
 await page.getByLabel('Street address').fill('Green Street')
 await expect(page.getByText('₹455')).toBeVisible()
 await page.getByRole('button',{name:'Place my order'}).click()
 await expect(page).toHaveURL(/\/orders\/order-1$/)
 await expect(page.getByRole('heading',{name:'Your order is in!'})).toBeVisible()
 for(const width of [320,350,375,390,430,768,1024,1440]){await page.setViewportSize({width,height:850});expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)}
 await expect(page.getByText('Payment pending',{exact:true})).toBeVisible()
 await expect(page.locator('.order-payment-method')).toContainText('Cash on delivery')
 await page.reload();await expect(page.getByRole('heading',{name:'Order GS-CHECK-1'})).toBeVisible()
 expect(checkoutCalls).toBe(1)
})

test('product detail back button falls back to the gift listing on direct entry',async({page})=>{await page.route('**/api/v1/**',route=>{const path=new URL(route.request().url()).pathname.replace('/api/v1','');if(path==='/auth/refresh')return route.fulfill({status:401,json:{detail:'No session'}});if(path==='/products/tiny-flower-gift')return route.fulfill({json:product});if(path==='/wishlist')return route.fulfill({json:[]});return route.fulfill({json:[]})});await page.goto('/gifts/tiny-flower-gift');await expect(page.getByRole('heading',{name:'Tiny flower gift'})).toBeVisible();await page.getByRole('button',{name:'Back'}).click();await expect(page).toHaveURL(/\/gifts$/)})

test('guest wishlist action resumes after customer login and returns to the intended page',async({page})=>{
 let saved=false
 await page.route('**/api/v1/**',async route=>{
  const path=new URL(route.request().url()).pathname.replace('/api/v1',''),method=route.request().method()
  if(path==='/auth/refresh')return route.fulfill({status:401,json:{detail:'No active session'}})
  if(path==='/auth/login')return route.fulfill({json:{access_token:'customer-token',user:customer}})
  if(path==='/products')return route.fulfill({json:[product]})
  if(path==='/wishlist'&&method==='GET')return route.fulfill({json:saved?[product]:[]})
  if(path==='/wishlist/10000000-0000-4000-8000-000000000001'&&method==='POST'){saved=true;return route.fulfill({json:{liked:true}})}
  if(path==='/cart')return route.fulfill({json:{items:[],total:0}})
  return route.fulfill({json:[]})
 })
 await page.goto('/gifts')
 await page.getByRole('button',{name:'Add Tiny flower gift to wishlist'}).click()
 await expect(page).toHaveURL(/\/login$/)
 await page.getByLabel('Email address').fill(customer.email)
 await page.locator('.password-control input').first().fill('GiftStudio!2026')
 await page.getByRole('button',{name:'Sign in'}).click()
 await expect(page).toHaveURL(/\/gifts$/)
 await expect(page.getByRole('button',{name:'Remove Tiny flower gift from wishlist'})).toHaveAttribute('aria-pressed','true')
})

test('UPI checkout retains the existing direct merchant payment and manual verification flow',async({page})=>{
 let checkoutCalls=0,submissionCalls=0
 const order={id:'upi-order',order_number:'GS-UPI-1',status:'AWAITING_PAYMENT',payment_status:'PENDING',payment_method:'UPI',subtotal:420,delivery_fee:35,total:455,discount:0,created_at:'2026-11-28T09:00:00Z',estimated_delivery_start:null,estimated_delivery_end:null,preparation_days:3,items:[{id:'line-upi',name:product.name,quantity:1,unit_price:420,preparation_days:3,customization:{},image_url:null}],address:{recipient_name:'Mina Test',phone:'9876543210',line1:'12 Green Street',house_number:'12',street_address:'Green Street',locality:'Camp',city:'Pune',district:'Pune',state:'Maharashtra',postal_code:'411001'},history:[{status:'AWAITING_PAYMENT',note:'Order placed',created_at:'2026-11-28T09:00:00Z'}],delivery_assignment:null,payment:{method:'UPI',status:'PENDING'}}
 await page.route('**/api/v1/**',async route=>{
  const url=new URL(route.request().url()),path=url.pathname.replace('/api/v1',''),method=route.request().method()
  if(path==='/auth/refresh')return route.fulfill({json:{access_token:'customer-token',user:customer}})
  if(path==='/cart')return route.fulfill({json:{items:[{id:'cart-1',product,quantity:1,line_total:420}],total:420}})
  if(path==='/settings/public')return route.fulfill({json:{enable_cod:true,enable_upi:true,business:{delivery_fee:'35'}}})
  if(path==='/addresses')return route.fulfill({json:[]})
  if(path==='/delivery-serviceability/411001')return route.fulfill({json:{pincode:'411001',serviceable:true,delivery_fee:null}})
  if(path==='/locations/pincode/411001')return route.fulfill({json:{pincode:'411001',state:'Maharashtra',districts:['Pune'],post_offices:[{name:'Camp',district:'Pune'}]}})
  if(path==='/checkout'&&method==='POST'){checkoutCalls++;return route.fulfill({status:201,json:{id:order.id,order_number:order.order_number,status:order.status,payment_status:order.payment_status,total:455}})}
  if(path==='/orders/upi-order')return route.fulfill({json:order})
  if(path==='/orders/upi-order/payment-details')return route.fulfill({json:{upi_uri:'upi://pay?pa=shop%40upi',qr_data_url:'data:image/png;base64,AA==',upi_id:'shop@upi',amount:'455.00',order_number:order.order_number}})
  if(path==='/orders/upi-order/payment-submissions'&&method==='POST'){submissionCalls++;return route.fulfill({status:201,json:{message:'Reference submitted',payment_status:'VERIFICATION_PENDING'}})}
  if(path==='/wishlist')return route.fulfill({json:[]})
  return route.fulfill({json:[]})
 })
 await page.goto('/checkout')
 await page.getByLabel('Recipient full name').fill('Mina Test');await page.getByLabel('Mobile number').fill('9876543210');await page.getByLabel('PIN code').fill('411001');await page.getByLabel('State / Union Territory').fill('Maharashtra');await page.getByLabel('District').fill('Pune');await page.getByLabel('City / town').fill('Pune');await page.getByLabel('Locality / post office').fill('Camp');await page.getByLabel('House / flat number').fill('12');await page.getByLabel('Street address').fill('Green Street')
 await page.getByText('Direct merchant UPI').click()
 await page.getByRole('button',{name:'Place my order'}).click()
 await expect(page).toHaveURL(/\/orders\/upi-order$/)
 await page.getByRole('link',{name:'Continue to UPI payment'}).click()
 await expect(page.getByRole('heading',{name:'Pay for GS-UPI-1'})).toBeVisible()
 await page.getByLabel('UPI transaction reference (UTR)').fill('123456789012')
 await page.getByRole('button',{name:'Submit for shop verification'}).click()
 await expect(page.getByText('Reference sent for manual verification')).toBeVisible()
 expect(checkoutCalls).toBe(1);expect(submissionCalls).toBe(1)
})
