from sqlalchemy import select
from app.db import SessionLocal
from app.models import Category,BusinessSetting,Banner
CATEGORIES=[("Birthday Gifts","birthday"),("Anniversary Gifts","anniversary"),("Photo Gifts","photo-gifts"),("Chocolate Bouquets","chocolate-bouquets"),("Handmade Crafts","handmade-crafts"),("Gift Hampers","gift-hampers"),("Scrapbooks","scrapbooks"),("Customized Gifts","customized-gifts"),("Occasion Gifts","occasion-gifts")]
def main():
 with SessionLocal() as db:
  for i,(name,slug) in enumerate(CATEGORIES):
   if not db.scalar(select(Category).where(Category.slug==slug)):db.add(Category(name=name,slug=slug,image_url=f"/assets/categories/{slug}.webp",sort_order=i))
  for key,value in {"business_name":"GiftStudio","contact_email":"","contact_phone":"","upi_id":"","enable_upi":"false"}.items():
   if not db.get(BusinessSetting,key):db.add(BusinessSetting(key=key,value=value))
  for i,title in enumerate(["A little joy, made just for you","Celebrate the moments","Turn memories into gifts","Made personal, made with love"]):
   img=["hero-main","hero-celebration","hero-memories","hero-personalized"][i]
   if not db.scalar(select(Banner).where(Banner.title==title)):db.add(Banner(title=title,image_url=f"/assets/banners/{img}.webp",sort_order=i))
  db.commit()
 print("Initial categories and editable defaults are ready.")
if __name__=="__main__":main()
