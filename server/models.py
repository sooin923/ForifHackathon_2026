from sqlalchemy import (Column, Integer, Text, ForeignKey, ForeignKeyConstraint,
                        PrimaryKeyConstraint, CheckConstraint, func, text)
from db import Base


class Food(Base):
    __tablename__ = "foods"
    id = Column(Integer, primary_key=True)
    name = Column(Text, nullable=False, unique=True)


class FoodSynonym(Base):
    __tablename__ = "food_synonyms"
    synonym = Column(Text, primary_key=True)
    food_id = Column(Integer, ForeignKey("foods.id"), nullable=False)


class Ingredient(Base):
    __tablename__ = "ingredients"
    id = Column(Integer, primary_key=True)
    food_id = Column(Integer, ForeignKey("foods.id"))
    name = Column(Text, nullable=False)
    amount = Column(Text)


class Recipe(Base):
    __tablename__ = "recipes"
    id = Column(Text, primary_key=True)
    source = Column(Text, nullable=False)
    title = Column(Text, nullable=False)
    category = Column(Text)
    servings = Column(Integer)
    servings_raw = Column(Text)
    cooking_time = Column(Integer)
    cooking_time_raw = Column(Text)
    difficulty = Column(Text)
    ingredients_raw = Column(Text)
    embed_text = Column(Text)
    source_url = Column(Text)
    image_url = Column(Text)
    created_at = Column(Text, server_default=text("CURRENT_TIMESTAMP"))


class Analysis(Base):
    """뒤에서 돌리는 AI 분석 작업. 레시피로 저장하면 지운다."""
    __tablename__ = "analyses"
    id = Column(Integer, primary_key=True)
    text = Column(Text)             # text와 url 중 하나만 있다
    url = Column(Text)
    status = Column(Text, nullable=False)
    error = Column(Text)            # failed일 때 이유
    draft = Column(Text)            # ready일 때 레시피 JSON. 앱에서 고친 내용으로 덮어쓴다
    created_at = Column(Text, server_default=func.current_timestamp())
    __table_args__ = (
        CheckConstraint("status IN ('running', 'ready', 'failed')"),
        {"sqlite_autoincrement": True},  # 지운 작업의 번호를 다시 쓰면 늦게 끝난 결과가 새 작업에 들어간다
    )


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"
    id = Column(Integer, primary_key=True)
    recipe_id = Column(Text, ForeignKey("recipes.id"), nullable=False)
    food_id = Column(Integer, ForeignKey("foods.id"))
    name = Column(Text, nullable=False)
    amount = Column(Text)


class RecipeStep(Base):
    __tablename__ = "recipe_steps"
    recipe_id = Column(Text, ForeignKey("recipes.id"), nullable=False)
    order_no = Column(Integer, nullable=False)
    description = Column(Text, nullable=False)
    __table_args__ = (PrimaryKeyConstraint("recipe_id", "order_no"),)


class ScheduleStep(Base):
    __tablename__ = "schedule_steps"
    recipe_id = Column(Text, ForeignKey("recipes.id"), nullable=False)
    step_no = Column(Integer, nullable=False)
    description = Column(Text, nullable=False)
    minutes = Column(Integer)
    minutes_estimated = Column(Integer)  # 원문에 없어 예상한 시간이면 1
    uses_burner = Column(Integer)   # null != 0
    cookware = Column(Text)
    needs_hands = Column(Integer)   # null != 0
    is_prep = Column(Integer)       # null != 0
    wait_level = Column(Integer)    # 방치 등급 1~3
    continuous_from = Column(Integer)  # 같은 화구에서 이어야 하는 앞 단계
    __table_args__ = (
        PrimaryKeyConstraint("recipe_id", "step_no"),
        CheckConstraint("wait_level IN (1, 2, 3)"),
        ForeignKeyConstraint(["recipe_id", "continuous_from"],
                             ["schedule_steps.recipe_id", "schedule_steps.step_no"]),
    )


class StepDependency(Base):
    __tablename__ = "step_dependencies"
    recipe_id = Column(Text, nullable=False)
    step_no = Column(Integer, nullable=False)
    depends_on = Column(Integer, nullable=False)
    __table_args__ = (
        PrimaryKeyConstraint("recipe_id", "step_no", "depends_on"),
        ForeignKeyConstraint(["recipe_id", "step_no"],
                             ["schedule_steps.recipe_id", "schedule_steps.step_no"]),
        ForeignKeyConstraint(["recipe_id", "depends_on"],
                             ["schedule_steps.recipe_id", "schedule_steps.step_no"]),
    )
