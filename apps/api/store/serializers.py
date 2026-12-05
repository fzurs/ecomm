from rest_framework import serializers
from .models import Product, Category, Brand


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = serializers.ALL_FIELDS


class BrandChoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ["id", "name", "slug"]


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = serializers.ALL_FIELDS


class CategoryChoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description"]


class ProductChoiceSerializer(serializers.ModelSerializer):
    active_price = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = Product
        fields = [
            "id", "name", "slug", "price", "discount_percent", "active_price", "vat_rate", "stock", "image",
            "image_thumbnail"]


class ProductSerializer(serializers.ModelSerializer):
    brand = BrandSerializer(read_only=True, allow_null=True)
    brand_id = serializers.PrimaryKeyRelatedField(
        queryset=Brand.objects.all(),
        # write_only=True,
        source="brand",
        required=False,
        allow_null=True,
    )

    category = CategorySerializer(read_only=True, allow_null=True)
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
        # write_only=True,
        source="category",
        required=False,
        allow_null=True,
    )

    active_price = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = Product
        fields = serializers.ALL_FIELDS
        read_only_fields = ["created_at"]

    def create(self, validated_data):
        instance = super().create(validated_data)
        if not instance.sku: instance.generate_sku()
        return instance
            