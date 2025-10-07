import pygame
import serial
import random
import sys
import pygame.gfxdraw
import re
import math

WIDTH, HEIGHT = 800, 600
CELL_SIZE = 20
FPS = 4
GYRO_DEADZONE = 150
GYRO_SCALE = 0.0003
GYRO_SMOOTHING = 0.9

BG_COLOR = (10, 50, 20)
GRID_COLOR = (20, 80, 40)
SNAKE_COLOR = (50, 200, 100)
FOOD_COLOR = (255, 200, 0)
TEXT_COLOR = (230, 230, 230)
TITLE_COLOR = (0, 200, 255)
POWERUP_COLOR = (0, 100, 255)

MPU_PORT = 'COM10'
BAUD_RATE_MPU = 115200

pygame.init()
pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Super Noah-Snake-Game")
clock = pygame.time.Clock()
font = pygame.font.SysFont('Segoe UI', 28)
title_font = pygame.font.SysFont('Segoe UI', 36, bold=True)
small_font = pygame.font.SysFont('Segoe UI', 20)

try:
    eat_sound = pygame.mixer.Sound('collect_sound.wav')
    print("Loaded collect_sound.wav for eat")
except FileNotFoundError:
    print("Error: collect_sound.wav not found for eat")
    eat_sound = None
try:
    game_over_sound = pygame.mixer.Sound('collision_sound.wav')
    print("Loaded collision_sound.wav for game over")
except FileNotFoundError:
    print("Error: collision_sound.wav not found for game over")
    game_over_sound = None
try:
    powerup_sound = pygame.mixer.Sound('collect_sound.wav')
    print("Loaded collect_sound.wav for power-up")
except FileNotFoundError:
    print("Error: collect_sound.wav not found for power-up")
    powerup_sound = None
try:
    levelup_sound = pygame.mixer.Sound('collision_sound.wav')
    print("Loaded collision_sound.wav for level-up")
except FileNotFoundError:
    print("Error: collision_sound.wav not found for level-up")
    levelup_sound = None

try:
    background_image = pygame.image.load('jungle_bg.png')
    background_image = pygame.transform.scale(background_image, (WIDTH, HEIGHT))
except FileNotFoundError:
    background_image = None

try:
    ser_mpu = serial.Serial(MPU_PORT, BAUD_RATE_MPU, timeout=0.1)
except serial.SerialException:
    print(f"Error: Cannot connect to MPU6050 on {MPU_PORT}. Falling back to keyboard controls.")
    ser_mpu = None

HIGH_SCORE_FILE = 'highscore.txt'
try:
    with open(HIGH_SCORE_FILE, 'r') as f:
        high_score = int(f.read())
except FileNotFoundError:
    high_score = 0

def save_high_score(score):
    global high_score
    if score > high_score:
        high_score = score
        with open(HIGH_SCORE_FILE, 'w') as f:
            f.write(str(high_score))

def draw_text(text, font, color, surface, x, y, center=False):
    txt_obj = font.render(text, True, color)
    txt_rect = txt_obj.get_rect()
    if center:
        txt_rect.center = (x, y)
    else:
        txt_rect.topleft = (x, y)
    surface.blit(txt_obj, txt_rect)

def random_food_position(snake, obstacles):
    while True:
        x = random.randint(0, (WIDTH // CELL_SIZE) - 1)
        y = random.randint(0, (HEIGHT // CELL_SIZE) - 1)
        pos = (x * CELL_SIZE, y * CELL_SIZE)
        if pos not in snake and pos not in obstacles:
            return pos

def draw_grid():
    for x in range(0, WIDTH, CELL_SIZE):
        pygame.draw.line(screen, GRID_COLOR, (x, 0), (x, HEIGHT))
    for y in range(0, HEIGHT, CELL_SIZE):
        pygame.draw.line(screen, GRID_COLOR, (0, y), (WIDTH, y))

snake = [(WIDTH // 2, HEIGHT // 2)]
direction = (0, 0)
food_pos = random_food_position(snake, [])
food_type = 'normal'
score = 0
game_over = False
paused = False
show_grid = True
level = 1
obstacles = []
powerup_active = False
powerup_timer = 0
particles = []

gX_smooth = 0
gY_smooth = 0
gZ_smooth = 0

gyro_pattern = re.compile(r'gX\s*=\s*(-?\d+)\s*\|\s*gY\s*=\s*(-?\d+)\s*\|\s*gZ\s*=\s*(-?\d+)')

control_mode = 0

def get_direction():
    global direction, paused, gX_smooth, gY_smooth, gZ_smooth
    dx, dy = 0, 0

    if control_mode == 0:
        keys = pygame.key.get_pressed()
        if keys[pygame.K_LEFT]:
            dx, dy = -1, 0
        elif keys[pygame.K_RIGHT]:
            dx, dy = 1, 0
        elif keys[pygame.K_UP]:
            dx, dy = 0, -1
        elif keys[pygame.K_DOWN]:
            dx, dy = 0, 1
        if keys[pygame.K_p]:
            paused = not paused
        return (dx, dy)

    elif control_mode == 1:
        if ser_mpu:
            try:
                data = ser_mpu.readline().decode(errors='ignore').strip()
                if data.startswith("aX"):
                    match = gyro_pattern.search(data)
                    if match:
                        gX = int(match.group(1))
                        gY = int(match.group(2))
                        gZ = int(match.group(3))

                        if abs(gX) < GYRO_DEADZONE: gX = 0
                        if abs(gY) < GYRO_DEADZONE: gY = 0
                        if abs(gZ) < GYRO_DEADZONE: gZ = 0

                        gX_smooth = gX_smooth * GYRO_SMOOTHING + gX * (1 - GYRO_SMOOTHING)
                        gY_smooth = gY_smooth * GYRO_SMOOTHING + gY * (1 - GYRO_SMOOTHING)
                        gZ_smooth = gZ_smooth * GYRO_SMOOTHING + gZ * (1 - GYRO_SMOOTHING)

                        if abs(gY_smooth) > GYRO_DEADZONE * 2:
                            dx = 1 if gY_smooth > 0 else -1
                            dy = 0
                        elif abs(gX_smooth) > GYRO_DEADZONE * 2:
                            dy = 1 if gX_smooth > 0 else -1
                            dx = 0

                        return (dx, dy)
            except (ValueError, UnicodeDecodeError) as e:
                print(f"MPU serial error: {e}")
        return direction

    return (dx, dy)

def show_menu():
    screen.fill(BG_COLOR)
    if background_image:
        screen.blit(background_image, (0, 0))
    draw_text("Super Noah-Snake-Game", title_font, TITLE_COLOR, screen, WIDTH // 2, HEIGHT // 4, center=True)
    draw_text("Use arrows to move or 'M' for MPU6050", small_font, TEXT_COLOR, screen, WIDTH // 2, HEIGHT // 2 - 50, center=True)
    draw_text("Eat golden orbs to grow! Avoid edges and self.", small_font, TEXT_COLOR, screen, WIDTH // 2, HEIGHT // 2, center=True)
    draw_text("Power-ups: Blue orbs for speed boost!", small_font, TEXT_COLOR, screen, WIDTH // 2, HEIGHT // 2 + 50, center=True)
    draw_text("Press SPACE to start", font, FOOD_COLOR, screen, WIDTH // 2, HEIGHT // 2 + 150, center=True)
    pygame.display.flip()

show_menu()
waiting = True
while waiting:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            sys.exit()
    keys = pygame.key.get_pressed()
    if keys[pygame.K_SPACE] or get_direction() != (0, 0):
        waiting = False

while True:
    screen.fill(BG_COLOR)
    if background_image:
        screen.blit(background_image, (0, 0))
    if show_grid:
        draw_grid()

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            if ser_mpu:
                ser_mpu.close()
            save_high_score(score)
            pygame.quit()
            sys.exit()
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_g:
                show_grid = not show_grid
            if event.key == pygame.K_p:
                paused = not paused
            if event.key == pygame.K_f:
                pygame.display.toggle_fullscreen()
            if event.key == pygame.K_m:
                control_mode = 1 - control_mode

    if paused:
        draw_text("Paused", title_font, TEXT_COLOR, screen, WIDTH // 2, HEIGHT // 2, center=True)
        pygame.display.flip()
        clock.tick(5)
        continue

    if not game_over:
        new_dir = get_direction()
        if (new_dir[0] * -1, new_dir[1] * -1) != direction and new_dir != (0, 0):
            direction = new_dir

        if direction != (0, 0):
            new_head = (snake[0][0] + direction[0] * CELL_SIZE,
                        snake[0][1] + direction[1] * CELL_SIZE)

            if (new_head[0] < 0 or new_head[0] >= WIDTH or
                new_head[1] < 0 or new_head[1] >= HEIGHT):
                game_over = True
                if game_over_sound:
                    print("Playing collision_sound.wav for game over")
                    game_over_sound.play()

            if not powerup_active and (new_head in snake or new_head in obstacles):
                game_over = True
                if game_over_sound:
                    print("Playing collision_sound.wav for game over")
                    game_over_sound.play()

            snake.insert(0, new_head)

            if new_head == food_pos:
                score += 1
                save_high_score(score)
                if eat_sound:
                    print("Playing collect_sound.wav for eat")
                    eat_sound.play()
                food_center = (food_pos[0] + CELL_SIZE // 2, food_pos[1] + CELL_SIZE // 2)
                for _ in range(20):
                    particles.append([[food_center[0], food_center[1]], [random.randint(-5, 5), random.randint(-5, 5)], random.randint(10, 20)])
                if food_type == 'power':
                    powerup_active = True
                    powerup_timer = 60
                    if powerup_sound:
                        print("Playing collect_sound.wav for power-up")
                        powerup_sound.play()
                    FPS = 6
                else:
                    pass
                food_pos = random_food_position(snake, obstacles)
                food_type = 'power' if random.random() < 0.1 else 'normal'
            else:
                snake.pop()

            if score // 10 + 1 > level:
                level = score // 10 + 1
                FPS += 0.25
                for _ in range(level):
                    obstacles.append(random_food_position(snake, obstacles))
                if levelup_sound:
                    print("Playing collision_sound.wav for level-up")
                    levelup_sound.play()

        if powerup_active:
            powerup_timer -= 1
            if powerup_timer <= 0:
                powerup_active = False
                FPS = 4

    for obs in obstacles:
        obs_center = (obs[0] + CELL_SIZE // 2, obs[1] + CELL_SIZE // 2)
        pygame.gfxdraw.filled_circle(screen, *obs_center, CELL_SIZE // 2, (100, 100, 100))

    food_center = (food_pos[0] + CELL_SIZE // 2, food_pos[1] + CELL_SIZE // 2)
    color = POWERUP_COLOR if food_type == 'power' else FOOD_COLOR
    pygame.gfxdraw.filled_circle(screen, *food_center, CELL_SIZE // 2, color)
    pygame.gfxdraw.aacircle(screen, *food_center, CELL_SIZE // 2 - 2, (255, 255, 255))

    for i, segment in enumerate(snake):
        seg_center = (segment[0] + CELL_SIZE // 2, segment[1] + CELL_SIZE // 2)
        radius = CELL_SIZE // 2 - (i // len(snake) * 2)
        snake_color = SNAKE_COLOR if not powerup_active else (255, 255, 0)
        pygame.gfxdraw.filled_circle(screen, *seg_center, radius, snake_color)
        if i == 0:
            eye_offset = CELL_SIZE // 4
            eye_color = (255, 255, 255)
            if direction[0] > 0:
                eyes = [(seg_center[0] + eye_offset, seg_center[1] - eye_offset // 2), (seg_center[0] + eye_offset, seg_center[1] + eye_offset // 2)]
            elif direction[0] < 0:
                eyes = [(seg_center[0] - eye_offset, seg_center[1] - eye_offset // 2), (seg_center[0] - eye_offset, seg_center[1] + eye_offset // 2)]
            elif direction[1] > 0:
                eyes = [(seg_center[0] - eye_offset // 2, seg_center[1] + eye_offset), (seg_center[0] + eye_offset // 2, seg_center[1] + eye_offset)]
            else:
                eyes = [(seg_center[0] - eye_offset // 2, seg_center[1] - eye_offset), (seg_center[0] + eye_offset // 2, seg_center[1] - eye_offset)]
            for eye in eyes:
                pygame.gfxdraw.filled_circle(screen, *eye, 3, eye_color)

    for p in particles[:]:
        pygame.draw.circle(screen, FOOD_COLOR, (int(p[0][0]), int(p[0][1])), p[2] // 2)
        p[0][0] += p[1][0]
        p[0][1] += p[1][1]
        p[2] -= 1
        if p[2] <= 0:
            particles.remove(p)

    draw_text("Super Noah-Snake-Game", title_font, TITLE_COLOR, screen, 10, 10)
    draw_text(f"Score: {score} | High: {high_score} | Level: {level}", font, TEXT_COLOR, screen, 10, HEIGHT - 40)
    if powerup_active:
        draw_text("Power-Up Active!", small_font, POWERUP_COLOR, screen, WIDTH - 200, 10)
    draw_text(f"Control: {'Keyboard' if control_mode == 0 else 'MPU6050'}", small_font, TEXT_COLOR, screen, WIDTH - 200, HEIGHT - 40)

    if game_over:
        screen.fill((100, 0, 0, 100), special_flags=pygame.BLEND_RGBA_MULT)
        draw_text("Game Over! You hit the edge.", font, FOOD_COLOR, screen, WIDTH // 2, HEIGHT // 2 - 50, center=True)
        draw_text(f"Final Score: {score}", font, TEXT_COLOR, screen, WIDTH // 2, HEIGHT // 2, center=True)
        draw_text("Press R to Restart", font, FOOD_COLOR, screen, WIDTH // 2, HEIGHT // 2 + 50, center=True)
        keys = pygame.key.get_pressed()
        if keys[pygame.K_r]:
            snake = [(WIDTH // 2, HEIGHT // 2)]
            direction = (0, 0)
            food_pos = random_food_position(snake, [])
            food_type = 'normal'
            score = 0
            game_over = False
            level = 1
            obstacles = []
            powerup_active = False
            FPS = 4

    pygame.display.flip()
    clock.tick(FPS)